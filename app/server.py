#!/usr/bin/env python3

import json
import re
import os
import sys
import alarms_api
import bluetooth_api
import i18n
import kuma_utils
import midi_api
import patterns_api
import sounds_api
import weather_utils
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
if str(PROJECT_DIR) not in sys.path:
    sys.path.insert(0, str(PROJECT_DIR))

from audio.manager_client import send_command as send_audio_command
DATA_FILE = Path("/tmp/wallclock/data.json")
SETTINGS_FILE = APP_DIR / "settings.json"

CONFIG = json.loads(SETTINGS_FILE.read_text())
HOST = CONFIG["server"]["host"]
PORT = int(CONFIG["server"]["port"])
BRIGHTNESS_CFG = CONFIG.get("brightness", {})
BRIGHTNESS_URL = f"http://{BRIGHTNESS_CFG.get('host', '127.0.0.1')}:{int(BRIGHTNESS_CFG.get('port', 8081))}"


ASSET_REF_RE = re.compile(r"""(?P<attr>\b(?:src|href)=["'])(?P<prefix>/?)(?P<filename>[A-Za-z0-9._-]+\.(?:js|css))(?P<quote>["'])""")


def inject_asset_versions(html):
    """Aggiunge ?v=<mtime> agli asset locali CSS/JS per evitare cache obsolete del browser."""
    def replace(match):
        filename = match.group("filename")
        asset_file = APP_DIR / filename
        try:
            version = int(asset_file.stat().st_mtime)
        except OSError:
            return match.group(0)
        return f"{match.group('attr')}{match.group('prefix')}{filename}?v={version}{match.group('quote')}"

    return ASSET_REF_RE.sub(replace, html)


def resolve_screensaver_settings(config):
    """Restituisce la configurazione validata del salvaschermo HTML5."""
    raw = config.get("screensaver") if isinstance(config, dict) else None
    if not isinstance(raw, dict):
        raw = {}

    try:
        timeout_minutes = int(raw.get("timeout_minutes", 5))
    except (TypeError, ValueError):
        timeout_minutes = 5
    timeout_minutes = max(1, min(120, timeout_minutes))

    return {
        "enabled": bool(raw.get("enabled", False)),
        "timeout_minutes": timeout_minutes,
        "show_seconds": bool(raw.get("show_seconds", False)),
        "show_date": bool(raw.get("show_date", True)),
        "show_weather": bool(raw.get("show_weather", True)),
    }


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(APP_DIR), **kwargs)

    def end_headers(self):
        # Impedisce ai browser di applicare cache euristica ai file statici (JS/CSS)
        has_cache_control = any(
            line.lower().startswith(b"cache-control:")
            for line in getattr(self, "_headers_buffer", [])
        )
        if not has_cache_control:
            self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_settings(self):
        return json.loads(SETTINGS_FILE.read_text())

    def write_settings(self, config):
        temporary = SETTINGS_FILE.with_name("settings.json.tmp")
        temporary.write_text(json.dumps(config, indent=2) + "\n")
        os.replace(temporary, SETTINGS_FILE)

    def read_data_snapshot(self):
        """Legge in modo sicuro lo snapshot corrente in /tmp/wallclock/data.json."""
        try:
            return json.loads(DATA_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def read_kuma_runtime_polling(self, expected_url):
        """Legge i metadati live di polling Uptime Kuma da /tmp/wallclock/data.json."""
        if not expected_url:
            return None
        data = self.read_data_snapshot()
        if not isinstance(data, dict):
            return None
        kuma = data.get("uptime_kuma")
        if not isinstance(kuma, dict):
            return None
        if kuma.get("status_page_url") != expected_url:
            return None
        polling = kuma.get("polling")
        if not isinstance(polling, dict):
            return None
        return dict(polling)

    def attach_kuma_polling(self, resolved):
        """Arricchisce la configurazione Uptime Kuma con lo stato di polling effettivo."""
        result = dict(resolved)
        runtime = (
            self.read_kuma_runtime_polling(result.get("status_page_url"))
            if result.get("enabled") and result.get("configured")
            else None
        )
        detected = runtime.get("detected_refresh_seconds") if runtime else None
        computed = kuma_utils.compute_polling_intervals(
            poll_mode=result.get("poll_mode", "auto"),
            manual_seconds=result.get("poll_interval_seconds", kuma_utils.DEFAULT_POLL_INTERVAL),
            detected_refresh_seconds=detected,
            fallback_seconds=result.get("fallback_interval_seconds", kuma_utils.DEFAULT_POLL_INTERVAL),
        )
        alert_active = bool(runtime.get("alert_active")) if runtime else False
        computed["alert_active"] = alert_active
        computed["active_seconds"] = (
            computed["alert_seconds"] if alert_active else computed["normal_seconds"]
        )
        result["polling"] = computed
        return result

    def proxy_brightness(self, method="GET", body=None):
        """Inoltra la richiesta al servizio locale wallclock-brightness."""
        request = Request(BRIGHTNESS_URL, data=body, method=method)
        try:
            with urlopen(request, timeout=3) as response:
                data = json.loads(response.read().decode("utf-8"))
                self.send_json(response.status, data)
        except HTTPError as error:
            try:
                data = json.loads(error.read().decode("utf-8"))
            except (OSError, ValueError, json.JSONDecodeError):
                data = {"error": i18n.t("errors.brightness_error", code=error.code)}
            self.send_json(error.code, data)
        except (URLError, OSError, ValueError, json.JSONDecodeError):
            self.send_json(503, {"error": i18n.t("errors.brightness_unavailable")})

    def do_GET(self):
        request_path = urlsplit(self.path).path
        if request_path == "/api/brightness":
            self.proxy_brightness("GET")
            return
        if request_path in ("/api/midi", "/api/midi/status", "/api/midi/availability",):
            try:
                result = midi_api.handle_get(self, urlsplit(self.path))
                self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except (OSError, RuntimeError) as error:
                self.send_json(503, {"error": str(error)})
            return

        if request_path in (
            "/api/patterns",
            "/api/patterns/status",
            "/api/patterns/availability",
            "/api/patterns/content",
        ):
            try:
                result = patterns_api.handle_get(self, urlsplit(self.path))
                self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except FileNotFoundError as error:
                self.send_json(404, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request_path in ("/api/sounds/settings", "/api/audio/settings"):
            try:
                result = sounds_api.handle_get(self, urlsplit(self.path))
                self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request_path == "/api/bluetooth/status":
            try:
                result = bluetooth_api.handle_get(self, urlsplit(self.path))
                self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request_path == "/api/display-settings":
            try:
                config = self.read_settings()
                display = config.get("display", {
                    "mode": "schedule",
                    "on_time": "07:00",
                    "off_time": "22:00"
                })
                self.send_json(200, display)
            except (OSError, json.JSONDecodeError):
                self.send_json(500, {"error": i18n.t("errors.settings_read_error")})
            return

        if request_path == "/api/uptime-kuma-settings":
            try:
                config = self.read_settings()
                resolved = self.attach_kuma_polling(kuma_utils.resolve_kuma_config(config))
                self.send_json(200, resolved)
            except (OSError, json.JSONDecodeError):
                self.send_json(500, {"error": i18n.t("errors.kuma_read_error")})
            return

        if request_path == "/api/uptime-kuma/alerts":
            try:
                alerts = kuma_utils.sync_and_get_kuma_alerts(self.read_data_snapshot())
                self.send_json(200, {"ok": True, **alerts})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.kuma_read_error")})
            return

        if request_path == "/api/weather/settings":
            try:
                config = self.read_settings()
                weather_cfg = weather_utils.resolve_weather_config(config)
                sun = weather_utils.compute_sun_times(weather_cfg["latitude"], weather_cfg["longitude"])
                self.send_json(200, {"ok": True, "weather": weather_cfg, "sun": sun})
            except (OSError, json.JSONDecodeError):
                self.send_json(500, {"error": i18n.t("errors.weather_read_error")})
            return

        if request_path == "/api/weather/search":
            try:
                params = parse_qs(urlsplit(self.path).query)
                query = (params.get("q") or [""])[0]
                results = weather_utils.search_locations(query, language=i18n.get_active_language())
                self.send_json(200, {"ok": True, "results": results})
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except (OSError, RuntimeError, json.JSONDecodeError) as error:
                self.send_json(503, {"error": str(error)})
            return

        if request_path == "/api/theme-settings":
            try:
                config = self.read_settings()
                theme_info = weather_utils.resolve_effective_theme(config)
                self.send_json(200, {"ok": True, **theme_info})
            except (OSError, json.JSONDecodeError):
                self.send_json(500, {"error": i18n.t("errors.theme_read_error")})
            return

        if request_path == "/api/language-settings":
            try:
                config = self.read_settings()
                lang_code = i18n.resolve_language_code(config)
                bundle = i18n.get_bundle(lang_code)
                self.send_json(200, {"ok": True, "code": lang_code, "available": bundle["available"], "bundle": bundle})
            except (OSError, json.JSONDecodeError):
                self.send_json(500, {"error": i18n.t("errors.language_read_error")})
            return

        if request_path == "/api/screensaver-settings":
            try:
                config = self.read_settings()
                ss = resolve_screensaver_settings(config)
                self.send_json(200, {"ok": True, "screensaver": ss})
            except (OSError, json.JSONDecodeError):
                self.send_json(500, {"error": i18n.t("errors.screensaver_read_error")})
            return

        if request_path == "/api/alarms/status":
            try:
                result = alarms_api.handle_get(self, urlsplit(self.path))
                self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        page_templates = {
            "/dashboard.html": "dashboard-actions.html",
            "/diagnostics.html": "diagnostics-actions.html",
            "/monitoring.html": "monitoring-actions.html",
            "/weather.html": "weather-actions.html",
            "/alarms.html": "alarms-actions.html",
            "/midi.html": "midi-actions.html",
            "/patterns.html": "patterns-actions.html",
            "/settings.html": "settings-actions.html",
        }

        if request_path in page_templates:
            try:
                page_file = APP_DIR / request_path.lstrip("/")
                header = (APP_DIR / "templates/header.html").read_text()
                footer = (APP_DIR / "templates/footer.html").read_text()
                actions = (APP_DIR / "templates" / page_templates[request_path]).read_text()
                page = page_file.read_text()

                if page.count("<header>") != 1 or page.count("</header>") != 1:
                    raise ValueError("Blocco header non univoco")
                if page.count("<footer") != 1 or page.count("</footer>") != 1:
                    raise ValueError("Blocco footer non univoco")
                if header.count("<!-- PAGE_ACTIONS -->") != 1:
                    raise ValueError("Segnaposto PAGE_ACTIONS non univoco")

                header = header.replace("<!-- PAGE_ACTIONS -->", actions.strip())
                start = page.index("<header>")
                end = page.index("</header>", start) + len("</header>")
                page = page[:start] + header.strip() + page[end:]

                start = page.index("<footer")
                end = page.index("</footer>", start) + len("</footer>")
                page = page[:start] + footer.strip() + page[end:]

                try:
                    lang_code = i18n.resolve_language_code(self.read_settings())
                except (OSError, json.JSONDecodeError):
                    lang_code = i18n.DEFAULT_LANGUAGE

                page = re.sub(r'<html\b[^>]*>', f'<html lang="{lang_code}">', page, count=1)
                i18n_bootstrap = i18n.render_client_bootstrap(lang_code)
                if "</head>" in page:
                    page = page.replace("</head>", f"  {i18n_bootstrap}\n</head>", 1)

                page = inject_asset_versions(page)

                body = page.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            except (OSError, ValueError) as error:
                self.send_error(500, f"Errore template WallClock: {error}")
            return

        super().do_GET()

    def do_POST(self):
        request = urlsplit(self.path)

        if request.path == "/api/brightness":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 256:
                    self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                    return

                raw = self.rfile.read(length).decode("utf-8").strip()
                if raw.startswith("{"):
                    payload = json.loads(raw)
                    value = int(payload.get("brightness"))
                else:
                    value = int(raw)

                self.proxy_brightness("POST", str(value).encode("utf-8"))
            except (ValueError, TypeError, json.JSONDecodeError):
                self.send_json(400, {"error": i18n.t("errors.brightness_invalid")})
            return

        if request.path.startswith("/api/midi/"):
            try:
                result = midi_api.handle_post(self, request)
                if result is None:
                    self.send_json(404, {"error": i18n.t("errors.endpoint_not_found")})
                else:
                    self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except FileExistsError as error:
                self.send_json(409, {"error": str(error)})
            except FileNotFoundError as error:
                self.send_json(404, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return
        if request.path.startswith("/api/patterns/"):
            try:
                result = patterns_api.handle_post(self, request)
                if result is None:
                    self.send_json(404, {"error": i18n.t("errors.endpoint_not_found")})
                else:
                    self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except FileExistsError as error:
                self.send_json(409, {"error": str(error)})
            except FileNotFoundError as error:
                self.send_json(404, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request.path.startswith("/api/sounds/") or request.path == "/api/audio/settings":
            try:
                result = sounds_api.handle_post(self, request)
                if result is None:
                    self.send_json(404, {"error": i18n.t("errors.endpoint_not_found")})
                else:
                    self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request.path.startswith("/api/alarms/") or request.path.startswith("/api/timers/"):
            try:
                result = alarms_api.handle_post(self, request)
                if result is None:
                    self.send_json(404, {"error": i18n.t("errors.endpoint_not_found")})
                else:
                    self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request.path.startswith("/api/bluetooth/"):
            try:
                result = bluetooth_api.handle_post(self, request)
                if result is None:
                    self.send_json(404, {"error": i18n.t("errors.endpoint_not_found")})
                else:
                    self.send_json(200, result)
            except ValueError as error:
                self.send_json(400, {"error": str(error)})
            except OSError as error:
                self.send_json(500, {"error": str(error)})
            except RuntimeError as error:
                self.send_json(503, {"error": str(error)})
            return

        if request.path == "/api/weather/settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                    return

                payload = json.loads(self.rfile.read(length))
                clean_weather = weather_utils.validate_weather_payload(payload)
                config = self.read_settings()
                config["weather"] = clean_weather
                self.write_settings(config)

                resolved = weather_utils.resolve_weather_config(config)
                sun = weather_utils.compute_sun_times(resolved["latitude"], resolved["longitude"])
                theme_info = weather_utils.resolve_effective_theme(config)
                self.send_json(200, {
                    "ok": True,
                    "weather": resolved,
                    "sun": sun,
                    "theme": theme_info,
                })
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.send_json(400, {"error": str(error)})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.weather_save_error")})
            return

        if request.path == "/api/language-settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 1024:
                    self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                    return

                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError(i18n.t("errors.json_invalid"))

                code = str(payload.get("code", "")).strip().lower()
                if code not in i18n.available_codes():
                    raise ValueError(i18n.t("errors.language_invalid", code=code))

                config = self.read_settings()
                config["language"] = {"code": code}
                self.write_settings(config)

                bundle = i18n.get_bundle(code)
                self.send_json(200, {"ok": True, "code": code, "available": bundle["available"], "bundle": bundle})
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.send_json(400, {"error": str(error)})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.language_save_error")})
            return

        if request.path == "/api/theme-settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 1024:
                    self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                    return

                payload = json.loads(self.rfile.read(length))
                mode = str(payload.get("mode", "")).strip().lower()
                if mode not in weather_utils.ALLOWED_THEME_MODES:
                    raise ValueError(i18n.t("errors.theme_invalid"))

                config = self.read_settings()
                config["theme"] = {"mode": mode}
                self.write_settings(config)

                theme_info = weather_utils.resolve_effective_theme(config)
                self.send_json(200, {"ok": True, **theme_info})
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.send_json(400, {"error": str(error)})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.theme_save_error")})
            return

        if request.path == "/api/screensaver-settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 1024:
                    self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                    return

                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError(i18n.t("errors.json_invalid"))

                try:
                    timeout_minutes = int(payload.get("timeout_minutes", 5))
                except (TypeError, ValueError) as error:
                    raise ValueError(i18n.t("errors.screensaver_timeout_invalid")) from error

                if not (1 <= timeout_minutes <= 120):
                    raise ValueError(i18n.t("errors.screensaver_timeout_range"))

                clean = {
                    "enabled": bool(payload.get("enabled", False)),
                    "timeout_minutes": timeout_minutes,
                    "show_seconds": bool(payload.get("show_seconds", False)),
                    "show_date": bool(payload.get("show_date", True)),
                    "show_weather": bool(payload.get("show_weather", True)),
                }

                config = self.read_settings()
                config["screensaver"] = clean
                self.write_settings(config)
                self.send_json(200, {"ok": True, "screensaver": clean})
            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.send_json(400, {"error": str(error)})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.screensaver_save_error")})
            return

        if request.path == "/api/uptime-kuma-settings":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 4096:
                    self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                    return

                payload = json.loads(self.rfile.read(length))
                if not isinstance(payload, dict):
                    raise ValueError(i18n.t("errors.json_invalid"))

                enabled = bool(payload.get("enabled", False))
                raw_url = str(payload.get("status_page_url") or "").strip()
                poll_mode, poll_interval_seconds = kuma_utils.validate_poll_settings(
                    payload.get("poll_mode"),
                    payload.get("poll_interval_seconds"),
                )

                if enabled:
                    normalized_url, _, _ = kuma_utils.parse_status_page_url(raw_url)
                elif raw_url:
                    # Se disabilitato, conserva l'URL se valido senza bloccare la disabilitazione
                    try:
                        normalized_url, _, _ = kuma_utils.parse_status_page_url(raw_url)
                    except ValueError:
                        normalized_url = ""
                else:
                    normalized_url = ""

                config = self.read_settings()
                config["uptime_kuma"] = {
                    "enabled": enabled,
                    "status_page_url": normalized_url,
                    "poll_mode": poll_mode,
                    "poll_interval_seconds": poll_interval_seconds,
                }

                # Rimuove eventuali vecchie chiavi API hardcoded nel blocco collector
                collector_cfg = config.get("collector")
                if isinstance(collector_cfg, dict):
                    collector_cfg.pop("kuma_config_url", None)
                    collector_cfg.pop("kuma_heartbeat_url", None)

                self.write_settings(config)
                resolved = self.attach_kuma_polling(kuma_utils.resolve_kuma_config(config))
                self.send_json(200, {"ok": True, "uptime_kuma": resolved})

            except (ValueError, TypeError, json.JSONDecodeError) as error:
                self.send_json(400, {"error": str(error)})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.kuma_save_error")})
            return

        if request.path == "/api/uptime-kuma/acknowledge":
            try:
                result = kuma_utils.acknowledge_current_down(self.read_data_snapshot())
                try:
                    send_audio_command(
                        "set_alerts",
                        statuses=result.get("effective_alerts", []),
                    )
                except Exception:
                    pass
                self.send_json(200, {"ok": True, **result})
            except OSError:
                self.send_json(500, {"error": i18n.t("errors.kuma_ack_error")})
            return

        if urlsplit(self.path).path != "/api/display-settings":
            self.send_json(404, {"error": i18n.t("errors.endpoint_not_found")})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 4096:
                self.send_json(400, {"error": i18n.t("errors.request_size_invalid")})
                return

            payload = json.loads(self.rfile.read(length))
            mode = payload.get("mode")
            on_time = payload.get("on_time")
            off_time = payload.get("off_time")

            if mode not in ("always", "schedule"):
                raise ValueError(i18n.t("errors.display_mode_invalid"))

            for value in (on_time, off_time):
                if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
                    raise ValueError(i18n.t("errors.display_time_invalid"))

            if mode == "schedule" and on_time == off_time:
                raise ValueError(i18n.t("errors.display_times_same"))

            config = self.read_settings()
            config["display"] = {
                "mode": mode,
                "on_time": on_time,
                "off_time": off_time
            }

            self.write_settings(config)

            self.send_json(200, {"ok": True, "display": config["display"]})

        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.send_json(400, {"error": str(error)})
        except OSError:
            self.send_json(500, {"error": i18n.t("errors.settings_save_error")})

    def translate_path(self, path):
        if urlsplit(path).path == "/data.json":
            return str(DATA_FILE)

        return super().translate_path(path)

    def log_message(self, format, *args):
        pass


server = ThreadingHTTPServer((HOST, PORT), Handler)
print(f"WallClock server attivo su http://{HOST}:{PORT}", flush=True)
server.serve_forever()

