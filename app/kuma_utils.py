#!/usr/bin/env python3
"""Funzioni condivise per validare e risolvere la configurazione Uptime Kuma."""

import contextlib
import fcntl
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import i18n

# Accetta URL di status page come:
#   https://monitoring.esempio.it/status/general
#   https://esempio.it/kuma/status/general/
#   http://192.168.1.10:3001/status/my-page
_STATUS_PATH_RE = re.compile(r"^(.*?)/status/([^/?#]+)/*$")

# Inverte l'URL API legacy (es. /api/status-page/general) per retrocompatibilità
_LEGACY_API_PATH_RE = re.compile(r"^(.*?)/api/status-page/([^/?#]+)/*$")

# Limiti e predefiniti per il polling adattivo di Uptime Kuma
DEFAULT_POLL_INTERVAL = 30
MIN_AUTO_POLL_INTERVAL = 15
MAX_AUTO_POLL_INTERVAL = 60
MIN_MANUAL_POLL_INTERVAL = 15
MAX_MANUAL_POLL_INTERVAL = 120
MIN_ALERT_POLL_INTERVAL = 10
CONFIG_REFRESH_INTERVAL = 300
ALLOWED_POLL_MODES = ("auto", "manual")

# Stato Acknowledge in RAM (sincronizzato tra server web e motore eventi audio)
ACK_STATE_DIR = Path("/tmp/wallclock")
ACK_STATE_FILE = ACK_STATE_DIR / "kuma-ack.json"
ACK_LOCK_FILE = ACK_STATE_DIR / "kuma-ack.lock"


@contextlib.contextmanager
def ack_state_lock():
    """Lock inter-processo in /tmp/wallclock per sincronizzare gli Acknowledge."""
    ACK_STATE_DIR.mkdir(parents=True, exist_ok=True)
    with ACK_LOCK_FILE.open("a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _load_ack_map_unlocked():
    try:
        raw = json.loads(ACK_STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    acknowledged = raw.get("acknowledged") if isinstance(raw, dict) else None
    if not isinstance(acknowledged, dict):
        return {}
    clean = {}
    for monitor_id, info in acknowledged.items():
        sid = str(monitor_id).strip()
        if not sid:
            continue
        if isinstance(info, dict):
            clean[sid] = {
                "name": str(info.get("name") or sid),
                "acknowledged_at": str(info.get("acknowledged_at") or ""),
            }
        else:
            clean[sid] = {"name": sid, "acknowledged_at": ""}
    return clean


def _save_ack_map_unlocked(ack_map):
    ACK_STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix="kuma-ack-",
            suffix=".tmp",
            dir=str(ACK_STATE_DIR),
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            json.dump({"acknowledged": ack_map}, tmp_file, ensure_ascii=False, indent=2)
        os.replace(tmp_path, ACK_STATE_FILE)
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def clear_ack_state():
    """Azzera tutti gli Acknowledge salvati in RAM."""
    with ack_state_lock():
        if _load_ack_map_unlocked():
            _save_ack_map_unlocked({})


def sync_and_get_kuma_alerts(data):
    """Sincronizza gli Acknowledge con lo stato corrente e restituisce i monitor DOWN.

    - Rimuove automaticamente l'Acknowledge appena un monitor rientra da DOWN.
    - Non rimuove gli Acknowledge durante un'indisponibilità temporanea di Uptime Kuma.
    - Azzera tutto se Uptime Kuma è disabilitato o non configurato.
    """
    kuma = (data or {}).get("uptime_kuma") if isinstance(data, dict) else None
    if not isinstance(kuma, dict):
        kuma = {}

    enabled = bool(kuma.get("enabled", False))
    configured = bool(kuma.get("configured", False))
    available = bool(kuma.get("available", False))

    with ack_state_lock():
        ack_map = _load_ack_map_unlocked()

        if not enabled or not configured:
            if ack_map:
                _save_ack_map_unlocked({})
            return {
                "enabled": enabled,
                "configured": configured,
                "available": False,
                "down_monitors": [],
                "unacknowledged_down": [],
                "acknowledged_ids": [],
                "has_pending": False,
            }

        if not available:
            return {
                "enabled": True,
                "configured": True,
                "available": False,
                "down_monitors": [],
                "unacknowledged_down": [],
                "acknowledged_ids": sorted(ack_map.keys()),
                "has_pending": False,
            }

        services = kuma.get("services") if isinstance(kuma.get("services"), list) else []
        current_down = []
        has_pending = False

        for service in services:
            if not isinstance(service, dict) or "id" not in service:
                continue
            status = str(service.get("status") or "").lower()
            if status == "down":
                sid = str(service["id"])
                current_down.append({
                    "id": sid,
                    "name": str(service.get("name") or sid),
                })
            elif status == "pending":
                has_pending = True

        current_down_ids = {item["id"] for item in current_down}
        pruned = {sid: info for sid, info in ack_map.items() if sid in current_down_ids}
        if pruned != ack_map:
            _save_ack_map_unlocked(pruned)

        down_monitors = [
            {
                "id": item["id"],
                "name": item["name"],
                "acknowledged": item["id"] in pruned,
            }
            for item in current_down
        ]
        unacknowledged_down = [
            {"id": item["id"], "name": item["name"]}
            for item in down_monitors
            if not item["acknowledged"]
        ]

        return {
            "enabled": True,
            "configured": True,
            "available": True,
            "down_monitors": down_monitors,
            "unacknowledged_down": unacknowledged_down,
            "acknowledged_ids": sorted(pruned.keys()),
            "has_pending": has_pending,
        }


def acknowledge_current_down(data):
    """Registra l'Acknowledge per tutti i monitor attualmente DOWN."""
    kuma = (data or {}).get("uptime_kuma") if isinstance(data, dict) else None
    if not isinstance(kuma, dict):
        kuma = {}

    enabled = bool(kuma.get("enabled", False))
    configured = bool(kuma.get("configured", False))
    available = bool(kuma.get("available", False))
    now_iso = datetime.now().astimezone().isoformat(timespec="seconds")

    with ack_state_lock():
        ack_map = _load_ack_map_unlocked()

        if not enabled or not configured or not available:
            return {
                "enabled": enabled,
                "configured": configured,
                "available": available,
                "down_monitors": [],
                "unacknowledged_down": [],
                "acknowledged_ids": sorted(ack_map.keys()),
                "has_pending": False,
                "effective_alerts": [],
            }

        services = kuma.get("services") if isinstance(kuma.get("services"), list) else []
        current_down = []
        has_pending = False

        for service in services:
            if not isinstance(service, dict) or "id" not in service:
                continue
            status = str(service.get("status") or "").lower()
            if status == "down":
                sid = str(service["id"])
                current_down.append({
                    "id": sid,
                    "name": str(service.get("name") or sid),
                })
            elif status == "pending":
                has_pending = True

        updated = {}
        for item in current_down:
            existing = ack_map.get(item["id"])
            updated[item["id"]] = {
                "name": item["name"],
                "acknowledged_at": (
                    existing.get("acknowledged_at")
                    if isinstance(existing, dict) and existing.get("acknowledged_at")
                    else now_iso
                ),
            }

        _save_ack_map_unlocked(updated)

        down_monitors = [
            {"id": item["id"], "name": item["name"], "acknowledged": True}
            for item in current_down
        ]

        return {
            "enabled": True,
            "configured": True,
            "available": True,
            "down_monitors": down_monitors,
            "unacknowledged_down": [],
            "acknowledged_ids": sorted(updated.keys()),
            "has_pending": has_pending,
            "effective_alerts": ["pending"] if has_pending else [],
        }


def _coerce_int(value):
    """Converte un valore numerico in int escludendo i booleani; restituisce None se non valido."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        cleaned = value.strip()
        if cleaned and re.fullmatch(r"-?\d+", cleaned):
            return int(cleaned)
    return None


def validate_poll_settings(poll_mode=None, poll_interval_seconds=None):
    """Valida modalità e intervallo manuale di polling per Uptime Kuma."""
    mode = "auto" if poll_mode is None or str(poll_mode).strip() == "" else str(poll_mode).strip().lower()
    if mode not in ALLOWED_POLL_MODES:
        raise ValueError(i18n.t("errors.kuma_poll_mode_invalid"))

    if poll_interval_seconds is None or str(poll_interval_seconds).strip() == "":
        seconds = DEFAULT_POLL_INTERVAL
    else:
        seconds = _coerce_int(poll_interval_seconds)
        if seconds is None:
            raise ValueError(i18n.t("errors.kuma_poll_interval_invalid"))
        if not (MIN_MANUAL_POLL_INTERVAL <= seconds <= MAX_MANUAL_POLL_INTERVAL):
            raise ValueError(
                i18n.t(
                    "errors.kuma_poll_interval_range",
                    min=MIN_MANUAL_POLL_INTERVAL,
                    max=MAX_MANUAL_POLL_INTERVAL,
                )
            )

    return mode, seconds


def extract_auto_refresh_interval(config_payload):
    """Estrae autoRefreshInterval (in secondi) dal JSON /api/status-page/<slug>."""
    if not isinstance(config_payload, dict):
        return None
    cfg = config_payload.get("config")
    if not isinstance(cfg, dict):
        return None
    raw = cfg.get("autoRefreshInterval")
    if raw is None:
        raw = cfg.get("auto_refresh_interval")
    parsed = _coerce_int(raw)
    if parsed is None or parsed < 0:
        return None
    return parsed


def compute_polling_intervals(
    poll_mode="auto",
    manual_seconds=DEFAULT_POLL_INTERVAL,
    detected_refresh_seconds=None,
    fallback_seconds=DEFAULT_POLL_INTERVAL,
):
    """Calcola intervallo normale, intervallo in allerta e sorgente effettiva.

    In stato di allerta (almeno un monitor PENDING o DOWN) il polling accelera a
    max(10, T // 2), così da ridurre latenza di notifica e richiami superflui al rientro.
    """
    mode = "manual" if str(poll_mode or "auto").strip().lower() == "manual" else "auto"

    fallback_int = _coerce_int(fallback_seconds)
    if fallback_int is None:
        fallback_int = DEFAULT_POLL_INTERVAL
    fallback_clamped = max(MIN_AUTO_POLL_INTERVAL, min(MAX_AUTO_POLL_INTERVAL, fallback_int))

    detected = _coerce_int(detected_refresh_seconds)
    if detected is not None and detected < 0:
        detected = None

    if mode == "manual":
        manual_int = _coerce_int(manual_seconds)
        if manual_int is None:
            manual_int = fallback_clamped
        normal = max(MIN_MANUAL_POLL_INTERVAL, min(MAX_MANUAL_POLL_INTERVAL, manual_int))
        source = "manual"
    else:
        if detected is not None and detected > 0:
            normal = max(MIN_AUTO_POLL_INTERVAL, min(MAX_AUTO_POLL_INTERVAL, detected))
            source = "status_page" if normal == detected else "status_page_clamped"
        else:
            normal = fallback_clamped
            source = "default"

    alert = max(MIN_ALERT_POLL_INTERVAL, normal // 2)
    return {
        "mode": mode,
        "source": source,
        "detected_refresh_seconds": detected,
        "normal_seconds": normal,
        "alert_seconds": alert,
    }


def parse_status_page_url(raw_url):
    """Valida l'URL pubblico della status page e ricava gli endpoint API.

    Restituisce una tupla: (normalized_status_url, api_config_url, api_heartbeat_url).
    Solleva ValueError con un messaggio leggibile se l'URL non è valido.
    """
    if not isinstance(raw_url, str):
        raise ValueError(i18n.t("errors.kuma_url_type"))

    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError(i18n.t("errors.kuma_url_empty"))

    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()

    if scheme not in ("http", "https"):
        raise ValueError(i18n.t("errors.kuma_url_scheme"))

    if not parts.hostname:
        raise ValueError(i18n.t("errors.kuma_url_host"))

    match = _STATUS_PATH_RE.match(parts.path)
    if not match:
        raise ValueError(i18n.t("errors.kuma_url_format"))

    base_path = match.group(1).rstrip("/")
    slug = match.group(2).strip()

    if not slug:
        raise ValueError(i18n.t("errors.kuma_url_slug"))

    normalized_status_url = urlunsplit((scheme, parts.netloc, f"{base_path}/status/{slug}", "", ""))
    api_config_url = urlunsplit((scheme, parts.netloc, f"{base_path}/api/status-page/{slug}", "", ""))
    api_heartbeat_url = urlunsplit((scheme, parts.netloc, f"{base_path}/api/status-page/heartbeat/{slug}", "", ""))

    return normalized_status_url, api_config_url, api_heartbeat_url


def _derive_status_url_from_api(api_url):
    """Ricava l'URL pubblico della status page partendo dal vecchio endpoint API."""
    if not isinstance(api_url, str) or not api_url.strip():
        return ""
    parts = urlsplit(api_url.strip())
    match = _LEGACY_API_PATH_RE.match(parts.path)
    if not match:
        return ""
    base_path = match.group(1).rstrip("/")
    slug = match.group(2).strip()
    return urlunsplit((parts.scheme.lower(), parts.netloc, f"{base_path}/status/{slug}", "", ""))


def resolve_kuma_config(config):
    """Risolve lo stato effettivo di Uptime Kuma dal dizionario di settings.json.

    Supporta la nuova sezione `uptime_kuma` (incluse modalità/intervallo di polling)
    e mantiene compatibilità di sola lettura con le vecchie chiavi `collector.kuma_*`.
    """
    collector = config.get("collector") if isinstance(config.get("collector"), dict) else {}
    raw_fallback = _coerce_int(collector.get("kuma_interval_seconds"))
    fallback_interval = (
        max(MIN_AUTO_POLL_INTERVAL, min(MAX_AUTO_POLL_INTERVAL, raw_fallback))
        if raw_fallback is not None
        else DEFAULT_POLL_INTERVAL
    )

    if "uptime_kuma" in config and isinstance(config["uptime_kuma"], dict):
        kuma = config["uptime_kuma"]
        enabled = bool(kuma.get("enabled", False))
        raw_url = str(kuma.get("status_page_url") or "").strip()

        raw_mode = str(kuma.get("poll_mode") or "auto").strip().lower()
        poll_mode = raw_mode if raw_mode in ALLOWED_POLL_MODES else "auto"

        raw_manual = _coerce_int(kuma.get("poll_interval_seconds"))
        if raw_manual is None:
            poll_interval_seconds = fallback_interval
        else:
            poll_interval_seconds = max(
                MIN_MANUAL_POLL_INTERVAL,
                min(MAX_MANUAL_POLL_INTERVAL, raw_manual),
            )

        poll_fields = {
            "poll_mode": poll_mode,
            "poll_interval_seconds": poll_interval_seconds,
            "fallback_interval_seconds": fallback_interval,
        }

        if not enabled:
            normalized_url = raw_url
            api_config_url = None
            api_heartbeat_url = None
            if raw_url:
                try:
                    normalized_url, api_config_url, api_heartbeat_url = parse_status_page_url(raw_url)
                except ValueError:
                    pass
            return {
                "enabled": False,
                "configured": False,
                "status_page_url": normalized_url,
                "api_config_url": api_config_url,
                "api_heartbeat_url": api_heartbeat_url,
                "error": None,
                **poll_fields,
            }

        if not raw_url:
            return {
                "enabled": True,
                "configured": False,
                "status_page_url": "",
                "api_config_url": None,
                "api_heartbeat_url": None,
                "error": None,
                **poll_fields,
            }

        try:
            normalized_url, api_config_url, api_heartbeat_url = parse_status_page_url(raw_url)
            return {
                "enabled": True,
                "configured": True,
                "status_page_url": normalized_url,
                "api_config_url": api_config_url,
                "api_heartbeat_url": api_heartbeat_url,
                "error": None,
                **poll_fields,
            }
        except ValueError as exc:
            return {
                "enabled": True,
                "configured": False,
                "status_page_url": raw_url,
                "api_config_url": None,
                "api_heartbeat_url": None,
                "error": str(exc),
                **poll_fields,
            }

    # Retrocompatibilità con la configurazione legacy nel blocco `collector`
    legacy_config_url = str(collector.get("kuma_config_url") or "").strip()
    legacy_heartbeat_url = str(collector.get("kuma_heartbeat_url") or "").strip()
    legacy_poll_fields = {
        "poll_mode": "auto",
        "poll_interval_seconds": fallback_interval,
        "fallback_interval_seconds": fallback_interval,
    }

    if legacy_config_url and legacy_heartbeat_url:
        return {
            "enabled": True,
            "configured": True,
            "status_page_url": _derive_status_url_from_api(legacy_config_url),
            "api_config_url": legacy_config_url,
            "api_heartbeat_url": legacy_heartbeat_url,
            "error": None,
            **legacy_poll_fields,
        }

    return {
        "enabled": False,
        "configured": False,
        "status_page_url": "",
        "api_config_url": None,
        "api_heartbeat_url": None,
        "error": None,
        **legacy_poll_fields,
    }
