#!/usr/bin/env python3

import json
import os
import platform
import shutil
import shlex
import socket
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import hardware_utils
import kuma_utils
import weather_utils

BASE = Path(__file__).resolve().parent
PROJECT_ROOT = BASE.parent
SETTINGS_FILE = BASE / "settings.json"
CONFIG = json.loads(SETTINGS_FILE.read_text())
SETTINGS = CONFIG.get("collector", {})

OUTPUT = Path("/tmp/wallclock/data.json")
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

CONFIGURED_INTERFACE = SETTINGS.get("interface", "auto")
INTERVAL = max(1, int(SETTINGS.get("interval_seconds", 5)))
DIAGNOSTICS_INTERVAL = 30
STORAGE_MOUNTS = hardware_utils.resolve_storage_mounts(
    SETTINGS.get("storage_mounts"),
    PROJECT_ROOT,
)

UA = (
    "Mozilla/5.0 (X11; Linux aarch64) "
    "AppleWebKit/537.36 Chrome/156.0.0.0 Safari/537.36"
)

settings_mtime = None
current_config = CONFIG
kuma_settings = kuma_utils.resolve_kuma_config(CONFIG)
last_kuma_url_key = None
last_kuma_poll_key = None
last_kuma_config_fetch = 0.0
last_kuma_config_attempt = 0.0
last_kuma_heartbeat_fetch = 0.0
kuma_config_payload = None
kuma_config_etag = None
kuma_heartbeat_payload = None
kuma_heartbeat_etag = None
kuma_detected_refresh = None
kuma_cache = None
kuma_error = None

weather_settings = weather_utils.resolve_weather_config(CONFIG)
last_weather_key = None
last_weather_fetch = 0
weather_cache = None
weather_error = None

last_diagnostics_fetch = 0
diagnostics_cache = None


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_command(command, timeout=3):
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


def read_network():
    interface = hardware_utils.resolve_network_interface(CONFIGURED_INTERFACE)
    result = {
        "interface": interface,
        "type": hardware_utils.network_interface_type(interface),
        "online": False,
        "ipv4": [],
        "ipv6": []
    }

    try:
        result["online"] = (
            Path(f"/sys/class/net/{interface}/operstate")
            .read_text().strip() == "up"
        )

        raw = subprocess.check_output(
            ["ip", "-j", "addr", "show", "dev", interface],
            text=True,
            timeout=3
        )

        interfaces = json.loads(raw)

        for interface in interfaces:
            for address in interface.get("addr_info", []):
                if address.get("family") == "inet":
                    result["ipv4"].append(address["local"])
                elif (
                    address.get("family") == "inet6"
                    and address.get("scope") == "global"
                ):
                    result["ipv6"].append(address["local"])

    except Exception as exc:
        result["error"] = str(exc)

    return result


def read_system():
    temperature = None

    try:
        temperature = (
            int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())
            / 1000
        )
    except Exception:
        pass

    cpu_frequency = None

    try:
        cpu_frequency = round(
            int(Path("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq").read_text())
            / 1000
        )
    except Exception:
        pass

    memory = {}

    try:
        values = {}

        for line in Path("/proc/meminfo").read_text().splitlines():
            key, value = line.split(":", 1)
            values[key] = int(value.strip().split()[0])

        total = values["MemTotal"]
        available = values["MemAvailable"]
        used = total - available

        memory = {
            "total_mb": round(total / 1024),
            "available_mb": round(available / 1024),
            "used_mb": round(used / 1024),
            "used_percent": round(used / total * 100, 1)
        }
    except Exception:
        pass

    try:
        load = [
            float(value)
            for value in Path("/proc/loadavg").read_text().split()[:3]
        ]
    except Exception:
        load = []

    throttling = {
        "available": False,
        "raw": None,
        "current": {},
        "historical": {}
    }

    output = read_command(["sudo", "-n", "/usr/bin/vcgencmd", "get_throttled"])

    if output and "=" in output:
        try:
            flags = int(output.split("=", 1)[1], 16)

            masks = {
                "undervoltage": 0x1,
                "frequency_capped": 0x2,
                "throttled": 0x4,
                "soft_temperature_limit": 0x8
            }

            throttling = {
                "available": True,
                "raw": output,
                "current": {
                    name: bool(flags & mask)
                    for name, mask in masks.items()
                },
                "historical": {
                    name: bool(flags & (mask << 4))
                    for name, mask in masks.items()
                }
            }
        except Exception:
            pass

    return {
        "temperature_c": temperature,
        "cpu_frequency_mhz": cpu_frequency,
        "memory": memory,
        "cpu_load": load,
        "throttling": throttling
    }


def read_route(version):
    command = ["ip", f"-{version}", "route", "show", "default"]
    output = read_command(command)

    if not output:
        return None

    for line in output.splitlines():
        fields = line.split()
        gateway = None
        interface = None

        if "via" in fields:
            index = fields.index("via")
            if index + 1 < len(fields):
                gateway = fields[index + 1]

        if "dev" in fields:
            index = fields.index("dev")
            if index + 1 < len(fields):
                interface = fields[index + 1]

        if gateway:
            return {
                "address": gateway,
                "interface": interface
            }

    return None

def read_service_status(unit):
    output = read_command([
        "systemctl", "show", unit,
        "--property=Type",
        "--property=ActiveState",
        "--property=SubState",
        "--property=Result",
        "--property=ExecMainStartTimestamp",
        "--no-pager"
    ])

    values = {}

    if output:
        for line in output.splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                values[key] = value

    unit_type = values.get("Type", "unknown")
    active = values.get("ActiveState", "unknown")
    sub = values.get("SubState", "unknown")
    result = values.get("Result", "unknown")
    started = values.get("ExecMainStartTimestamp", "")

    if active == "active" and unit.endswith(".timer") and sub == "waiting":
        status = "scheduled"
    elif active == "active":
        status = "active"
    elif active == "failed" or result not in ("success", "unknown", ""):
        status = "failed"
    elif unit_type == "oneshot" and active == "inactive" and result == "success":
        status = "completed" if started else "ready"
    else:
        status = active

    return {
        "unit": unit,
        "status": status,
        "active_state": active,
        "sub_state": sub,
        "result": result
    }

def read_reboot_status():
    """Read Debian's standard reboot-required indicators."""

    reboot_marker = Path("/run/reboot-required")
    packages_file = Path("/run/reboot-required.pkgs")

    if not reboot_marker.is_file():
        reboot_marker = Path("/var/run/reboot-required")

    if not packages_file.is_file():
        packages_file = Path("/var/run/reboot-required.pkgs")

    required = reboot_marker.is_file()
    packages = []

    if required and packages_file.is_file():
        try:
            for line in packages_file.read_text().splitlines():
                package = line.strip()

                if package and not package.startswith("#"):
                    if package not in packages:
                        packages.append(package)
        except Exception:
            pass

    return {
        "required": required,
        "packages": packages
    }


def _apt_repository_name(uri):
    """Return a readable name for a known APT repository."""

    parsed = urlsplit(uri)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()

    if host == "deb.debian.org":
        return "Debian Security" if "security" in path else "Debian"

    if host == "download.docker.com":
        return "Docker"

    if host == "archive.raspberrypi.com":
        return "Raspberry Pi"

    return host or uri


def _parse_deb822(text):
    """Parse APT Deb822 source stanzas without external dependencies."""

    stanzas = []
    fields = {}
    current_key = None

    for line in text.splitlines():
        if not line.strip():
            if fields:
                stanzas.append(fields)
            fields = {}
            current_key = None
            continue

        if line.lstrip().startswith("#"):
            continue

        if line[0].isspace() and current_key:
            fields[current_key] += " " + line.strip()
            continue

        if ":" not in line:
            current_key = None
            continue

        key, value = line.split(":", 1)
        current_key = key.strip().lower()
        fields[current_key] = value.strip()

    if fields:
        stanzas.append(fields)

    return stanzas


def read_apt_repositories():
    """Read enabled binary APT repositories from .sources and .list files."""

    repositories = []

    apt_dir = Path("/etc/apt/sources.list.d")
    source_files = [Path("/etc/apt/sources.list")]

    for pattern in ("*.sources", "*.list"):
        source_files.extend(sorted(apt_dir.glob(pattern)))

    for source_file in source_files:
        if not source_file.is_file():
            continue

        try:
            content = source_file.read_text(errors="replace")
        except Exception:
            continue

        if source_file.suffix == ".sources":
            for stanza in _parse_deb822(content):

                if stanza.get("enabled", "yes").lower() in ("no", "false", "0"):
                    continue

                if "deb" not in stanza.get("types", "").split():
                    continue

                uris = stanza.get("uris", "").split()
                suites = stanza.get("suites", "").split()
                components = stanza.get("components", "").split()
                architectures = stanza.get("architectures", "").split()

                for uri in uris:
                    repositories.append({
                        "name": _apt_repository_name(uri),
                        "uri": uri,
                        "suites": suites,
                        "components": components,
                        "architectures": architectures,
                        "file": source_file.name
                    })

        elif source_file.suffix == ".list":
            for line in content.splitlines():

                try:
                    fields = shlex.split(line, comments=True)
                except ValueError:
                    continue

                if not fields or fields[0] != "deb":
                    continue

                index = 1

                # Skip optional APT source options.
                if index < len(fields) and fields[index].startswith("["):
                    while index < len(fields) and not fields[index].endswith("]"):
                        index += 1
                    index += 1

                if len(fields) < index + 2:
                    continue

                uri = fields[index]
                suite = fields[index + 1]
                components = fields[index + 2:]

                repositories.append({
                    "name": _apt_repository_name(uri),
                    "uri": uri,
                    "suites": [suite],
                    "components": components,
                    "architectures": [],
                    "file": source_file.name
                })

    return sorted(
        repositories,
        key=lambda item: (
            item["name"].lower(),
            item["uri"],
            " ".join(item["suites"])
        )
    )

def read_diagnostics():
    global last_diagnostics_fetch, diagnostics_cache

    current = time.monotonic()

    if (
        diagnostics_cache is not None
        and current - last_diagnostics_fetch < DIAGNOSTICS_INTERVAL
    ):
        return diagnostics_cache

    last_diagnostics_fetch = current

    # Modello hardware
    try:
        model = Path("/proc/device-tree/model").read_text().rstrip("\0")
    except Exception:
        model = "Non disponibile"

    # Sistema operativo
    os_info = {}
    try:
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                os_info[key] = value.strip().strip('"')
    except Exception:
        pass

    # Uptime
    uptime_seconds = None
    uptime_human = None

    try:
        uptime_seconds = int(
            float(Path("/proc/uptime").read_text().split()[0])
        )

        days, remainder = divmod(uptime_seconds, 86400)
        hours, remainder = divmod(remainder, 3600)
        minutes = remainder // 60

        parts = []
        if days:
            parts.append(f"{days} giorni")
        if hours:
            parts.append(f"{hours} ore")
        if minutes or not parts:
            parts.append(f"{minutes} minuti")

        uptime_human = ", ".join(parts)
    except Exception:
        pass

    # Spazio disco (configurabile da settings.json o auto-rilevato)
    storage = []

    for mountpoint in STORAGE_MOUNTS:
        item = {
            "mountpoint": mountpoint,
            "mounted": False,
            "filesystem": None,
            "total_bytes": None,
            "used_bytes": None,
            "free_bytes": None,
            "used_percent": None
        }

        try:
            if os.path.ismount(mountpoint):
                disk = shutil.disk_usage(mountpoint)
                item.update({
                    "mounted": True,
                    "total_bytes": disk.total,
                    "used_bytes": disk.used,
                    "free_bytes": disk.free,
                    "used_percent": round(
                        disk.used / disk.total * 100, 1
                    ) if disk.total else 0
                })

                source = read_command([
                    "findmnt", "-n", "-o", "SOURCE",
                    "--target", mountpoint
                ])
                item["filesystem"] = source

        except Exception:
            pass

        storage.append(item)

    # Rete: MAC, velocità e gateway
    active_interface = hardware_utils.resolve_network_interface(CONFIGURED_INTERFACE)
    network = {
        "interface": active_interface,
        "type": hardware_utils.network_interface_type(active_interface),
        "mac": None,
        "speed_mbps": None,
        "gateway_ipv4": read_route(4),
        "gateway_ipv6": read_route(6)
    }

    try:
        network["mac"] = Path(
            f"/sys/class/net/{active_interface}/address"
        ).read_text().strip()
    except Exception:
        pass

    try:
        speed = int(Path(
            f"/sys/class/net/{active_interface}/speed"
        ).read_text().strip())

        if speed > 0:
            network["speed_mbps"] = speed
    except Exception:
        pass

    # Servizi WallClock: rilevamento automatico
    unit_output = read_command([
        "systemctl", "list-unit-files", "wallclock-*",
        "--no-legend", "--no-pager"
    ])

    units = []
    for line in (unit_output or "").splitlines():
        fields = line.split()
        if fields and fields[0].startswith("wallclock-"):
            units.append(fields[0])

    units = sorted(set(units))

    services = [
        read_service_status(unit)
        for unit in units
    ]

    # Riavvio e repository APT
    reboot_status = read_reboot_status()
    apt_repositories = read_apt_repositories()

    diagnostics_cache = {
        "hardware": {
            "model": model,
            "hostname": socket.gethostname(),
            "architecture": platform.machine()
        },
        "software": {
            "os": os_info.get("PRETTY_NAME", "Non disponibile"),
            "os_version": os_info.get("VERSION_ID"),
            "kernel": platform.release(),
            "python": platform.python_version(),
            "uptime_seconds": uptime_seconds,
            "uptime_human": uptime_human
        },
        "reboot": reboot_status,
        "repositories": apt_repositories,
        "storage": storage,
        "network": network,
        "services": services
    }

    return diagnostics_cache


def _parse_http_headers(raw_headers):
    """Estrae codice HTTP ed ETag dall'ultimo blocco di header restituito da curl."""
    blocks = [
        block.strip()
        for block in raw_headers.replace("\r\n", "\n").split("\n\n")
        if block.strip()
    ]
    if not blocks:
        return None, None

    lines = blocks[-1].splitlines()
    status_code = None
    etag = None

    if lines and lines[0].upper().startswith("HTTP/"):
        parts = lines[0].split()
        if len(parts) >= 2 and parts[1].isdigit():
            status_code = int(parts[1])

    for line in lines[1:]:
        if ":" in line:
            key, value = line.split(":", 1)
            if key.strip().lower() == "etag":
                etag = value.strip()

    return status_code, etag


def curl_json_conditional(url, etag=None):
    """Esegue GET JSON con supporto opzionale If-None-Match (ETag).

    Restituisce (payload, new_etag, not_modified).
    """
    hdr_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            prefix="wc-kuma-hdr-",
            suffix=".tmp",
            dir=str(OUTPUT.parent),
            delete=False,
        ) as hdr_file:
            hdr_path = Path(hdr_file.name)

        command = [
            "curl", "-4", "-sS",
            "--max-time", "10",
            "-A", UA,
            "-D", str(hdr_path),
        ]
        if etag:
            command.extend(["-H", f"If-None-Match: {etag}"])
        command.append(url)

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=12
        )

        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "Richiesta non riuscita")

        raw_headers = hdr_path.read_text(encoding="utf-8", errors="replace")
        status_code, new_etag = _parse_http_headers(raw_headers)

        if status_code == 304:
            return None, (new_etag or etag), True

        if status_code is None or not (200 <= status_code < 300):
            raise RuntimeError(f"HTTP {status_code or 'errore'}")

        return json.loads(result.stdout), new_etag, False
    finally:
        if hdr_path is not None:
            try:
                hdr_path.unlink()
            except OSError:
                pass


def reload_settings():
    """Rilegge le impostazioni dinamiche da settings.json quando il file cambia."""
    global settings_mtime, current_config, kuma_settings, weather_settings
    global CONFIGURED_INTERFACE, INTERVAL, STORAGE_MOUNTS, last_diagnostics_fetch

    try:
        current_mtime = SETTINGS_FILE.stat().st_mtime
        if settings_mtime == current_mtime:
            return
        config = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        current_config = config
        kuma_settings = kuma_utils.resolve_kuma_config(config)
        weather_settings = weather_utils.resolve_weather_config(config)

        collector_cfg = config.get("collector", {})
        try:
            INTERVAL = max(1, int(collector_cfg.get("interval_seconds", 5)))
        except (TypeError, ValueError):
            INTERVAL = 5

        new_interface = collector_cfg.get("interface", "auto")
        new_mounts = hardware_utils.resolve_storage_mounts(
            collector_cfg.get("storage_mounts"),
            PROJECT_ROOT,
        )
        if new_interface != CONFIGURED_INTERFACE or new_mounts != STORAGE_MOUNTS:
            CONFIGURED_INTERFACE = new_interface
            STORAGE_MOUNTS = new_mounts
            last_diagnostics_fetch = 0

        settings_mtime = current_mtime
    except (OSError, json.JSONDecodeError):
        pass


def read_weather():
    global last_weather_fetch, last_weather_key, weather_cache, weather_error

    reload_settings()

    enabled = weather_settings["enabled"]
    configured = weather_settings["configured"]
    interval_sec = weather_settings["interval_minutes"] * 60

    current_key = (
        enabled,
        configured,
        weather_settings["latitude"],
        weather_settings["longitude"],
        weather_settings["name"],
    )
    config_changed = current_key != last_weather_key
    last_weather_key = current_key

    if not enabled or not configured:
        weather_cache = {
            "enabled": enabled,
            "configured": False,
            "available": False,
            "fetched_at": None,
            "location": {
                "name": weather_settings["name"],
                "country": weather_settings["country"],
                "admin1": weather_settings["admin1"],
                "label": weather_settings["label"],
                "latitude": weather_settings["latitude"],
                "longitude": weather_settings["longitude"],
            },
            "sun": weather_utils.compute_sun_times(
                weather_settings["latitude"],
                weather_settings["longitude"],
            ),
        }
        weather_error = None
        last_weather_fetch = 0
        return

    current = time.monotonic()

    if not config_changed and weather_cache and weather_cache.get("available") and (current - last_weather_fetch < interval_sec):
        # Aggiorna comunque il flag is_day / alba-tramonto locale
        weather_cache["sun"] = weather_utils.compute_sun_times(
            weather_settings["latitude"],
            weather_settings["longitude"],
        )
        return

    # Evita ritentativi ogni 5s se Open-Meteo è momentaneamente irraggiungibile (attende almeno 60s)
    if not config_changed and last_weather_fetch > 0 and (current - last_weather_fetch < min(60, interval_sec)):
        return

    last_weather_fetch = current

    try:
        weather_cache = weather_utils.fetch_weather_data(weather_settings)
        weather_error = None
    except Exception as exc:
        weather_error = str(exc)
        if weather_cache is None or not weather_cache.get("configured") or config_changed:
            weather_cache = {
                "enabled": True,
                "configured": True,
                "available": False,
                "fetched_at": None,
                "location": {
                    "name": weather_settings["name"],
                    "country": weather_settings["country"],
                    "admin1": weather_settings["admin1"],
                    "label": weather_settings["label"],
                    "latitude": weather_settings["latitude"],
                    "longitude": weather_settings["longitude"],
                },
                "sun": weather_utils.compute_sun_times(
                    weather_settings["latitude"],
                    weather_settings["longitude"],
                ),
            }


def _build_kuma_services(config_payload, heartbeat_payload):
    """Combina configurazione monitor e ultimi heartbeat in un elenco uniforme."""
    heartbeat_list = (heartbeat_payload or {}).get("heartbeatList", {})
    uptime_list = (heartbeat_payload or {}).get("uptimeList", {})

    status_names = {
        0: "down",
        1: "up",
        2: "pending",
        3: "maintenance"
    }

    services = []
    known_ids = set()

    for group in (config_payload or {}).get("publicGroupList", []):
        for monitor in group.get("monitorList", []):
            monitor_id = str(monitor.get("id"))
            known_ids.add(monitor_id)
            records = heartbeat_list.get(monitor_id, [])

            latest = records[-1] if records else {}
            status = latest.get("status")
            uptime = uptime_list.get(f"{monitor_id}_24")

            services.append({
                "id": monitor_id,
                "name": monitor.get("name", "Servizio"),
                "type": monitor.get("type"),
                "status": status_names.get(status, "unknown"),
                "last_check": latest.get("time"),
                "ping_ms": latest.get("ping"),
                "uptime_24h": (
                    round(uptime * 100, 2)
                    if uptime is not None else None
                )
            })

    return services, known_ids


def _has_kuma_alert(services):
    return any(
        service.get("status") in ("down", "pending")
        for service in (services or [])
    )


def read_kuma():
    global last_kuma_url_key, last_kuma_poll_key
    global last_kuma_config_fetch, last_kuma_config_attempt, last_kuma_heartbeat_fetch
    global kuma_config_payload, kuma_config_etag
    global kuma_heartbeat_payload, kuma_heartbeat_etag
    global kuma_detected_refresh, kuma_cache, kuma_error

    reload_settings()

    enabled = kuma_settings["enabled"]
    configured = kuma_settings["configured"]
    status_page_url = kuma_settings["status_page_url"]
    config_url = kuma_settings["api_config_url"]
    heartbeat_url = kuma_settings["api_heartbeat_url"]
    config_error = kuma_settings["error"]
    poll_mode = kuma_settings["poll_mode"]
    poll_interval_seconds = kuma_settings["poll_interval_seconds"]
    fallback_interval_seconds = kuma_settings["fallback_interval_seconds"]

    url_key = (enabled, configured, config_url, heartbeat_url, config_error)
    url_changed = url_key != last_kuma_url_key
    last_kuma_url_key = url_key

    poll_key = (poll_mode, poll_interval_seconds, fallback_interval_seconds)
    poll_changed = poll_key != last_kuma_poll_key
    last_kuma_poll_key = poll_key

    if url_changed:
        kuma_config_payload = None
        kuma_config_etag = None
        kuma_heartbeat_payload = None
        kuma_heartbeat_etag = None
        kuma_detected_refresh = None
        last_kuma_config_fetch = 0.0
        last_kuma_config_attempt = 0.0
        last_kuma_heartbeat_fetch = 0.0

    # Uptime Kuma disabilitato o non ancora configurato: nessuna chiamata di rete
    if not enabled or not configured:
        kuma_cache = {
            "enabled": enabled,
            "configured": False,
            "available": False,
            "status_page_url": status_page_url,
            "fetched_at": None,
            "polling": None,
            "services": []
        }
        kuma_error = config_error
        return

    current = time.monotonic()

    in_alert_mode = bool(
        kuma_cache
        and kuma_cache.get("available")
        and _has_kuma_alert(kuma_cache.get("services"))
    )

    polling_info = kuma_utils.compute_polling_intervals(
        poll_mode=poll_mode,
        manual_seconds=poll_interval_seconds,
        detected_refresh_seconds=kuma_detected_refresh,
        fallback_seconds=fallback_interval_seconds,
    )
    effective_interval = (
        polling_info["alert_seconds"]
        if in_alert_mode
        else polling_info["normal_seconds"]
    )

    # Tolleranza di 0.25s per allineare il polling ai multipli esatti del loop
    if (
        not url_changed
        and last_kuma_heartbeat_fetch > 0.0
        and (current - last_kuma_heartbeat_fetch < effective_interval - 0.25)
    ):
        if poll_changed and isinstance(kuma_cache, dict) and kuma_cache.get("available"):
            kuma_cache["polling"] = {
                **polling_info,
                "active_seconds": effective_interval,
                "alert_active": in_alert_mode,
            }
        return

    last_kuma_heartbeat_fetch = current

    try:
        need_config = (
            url_changed
            or kuma_config_payload is None
            or (
                current - last_kuma_config_fetch
                >= kuma_utils.CONFIG_REFRESH_INTERVAL - 0.25
            )
        )

        if need_config:
            last_kuma_config_attempt = current
            try:
                cfg_payload, new_cfg_etag, cfg_not_modified = curl_json_conditional(
                    config_url,
                    etag=kuma_config_etag,
                )
                kuma_config_etag = new_cfg_etag
                if not cfg_not_modified and cfg_payload is not None:
                    kuma_config_payload = cfg_payload
                    kuma_detected_refresh = kuma_utils.extract_auto_refresh_interval(
                        cfg_payload
                    )
                last_kuma_config_fetch = current
            except Exception:
                if kuma_config_payload is None:
                    raise
                # Mantiene la configurazione in cache e ritenta tra 60s senza bloccare gli heartbeat
                last_kuma_config_fetch = (
                    current - kuma_utils.CONFIG_REFRESH_INTERVAL + 60.0
                )

        hb_payload, new_hb_etag, hb_not_modified = curl_json_conditional(
            heartbeat_url,
            etag=kuma_heartbeat_etag,
        )
        kuma_heartbeat_etag = new_hb_etag
        if not hb_not_modified and hb_payload is not None:
            kuma_heartbeat_payload = hb_payload

        if kuma_heartbeat_payload is None:
            raise RuntimeError("Risposta heartbeat Uptime Kuma non disponibile")

        services, known_ids = _build_kuma_services(
            kuma_config_payload,
            kuma_heartbeat_payload,
        )

        # Se negli heartbeat compare un nuovo monitor ID, ricarica subito la configurazione
        hb_ids = set((kuma_heartbeat_payload.get("heartbeatList") or {}).keys())
        if (
            hb_ids - known_ids
            and not need_config
            and (current - last_kuma_config_attempt >= 60.0)
        ):
            last_kuma_config_attempt = current
            try:
                cfg_payload, new_cfg_etag, cfg_not_modified = curl_json_conditional(
                    config_url,
                    etag=kuma_config_etag,
                )
                kuma_config_etag = new_cfg_etag
                if not cfg_not_modified and cfg_payload is not None:
                    kuma_config_payload = cfg_payload
                    kuma_detected_refresh = kuma_utils.extract_auto_refresh_interval(
                        cfg_payload
                    )
                    services, _ = _build_kuma_services(
                        kuma_config_payload,
                        kuma_heartbeat_payload,
                    )
                last_kuma_config_fetch = current
            except Exception:
                pass

        new_in_alert_mode = _has_kuma_alert(services)
        polling_info = kuma_utils.compute_polling_intervals(
            poll_mode=poll_mode,
            manual_seconds=poll_interval_seconds,
            detected_refresh_seconds=kuma_detected_refresh,
            fallback_seconds=fallback_interval_seconds,
        )
        new_active_seconds = (
            polling_info["alert_seconds"]
            if new_in_alert_mode
            else polling_info["normal_seconds"]
        )

        kuma_cache = {
            "enabled": True,
            "configured": True,
            "available": True,
            "status_page_url": status_page_url,
            "fetched_at": now_iso(),
            "polling": {
                **polling_info,
                "active_seconds": new_active_seconds,
                "alert_active": new_in_alert_mode,
            },
            "services": services
        }

        kuma_error = None

    except Exception as exc:
        kuma_error = str(exc)
        if kuma_cache is None or not kuma_cache.get("configured") or url_changed:
            kuma_cache = {
                "enabled": True,
                "configured": True,
                "available": False,
                "status_page_url": status_page_url,
                "fetched_at": None,
                "polling": {
                    **polling_info,
                    "active_seconds": effective_interval,
                    "alert_active": False,
                },
                "services": []
            }


def write_snapshot():
    data = {
        "updated_at": now_iso(),
        "system": read_system(),
        "network": read_network(),
        "diagnostics": read_diagnostics(),
        "uptime_kuma": kuma_cache,
        "uptime_kuma_error": kuma_error,
        "weather": weather_cache,
        "weather_error": weather_error,
        "theme": weather_utils.resolve_effective_theme(current_config),
    }

    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2)
    )
    os.replace(temporary, OUTPUT)


def main():
    print("WallClock collector avviato", flush=True)
    next_tick = time.monotonic()

    while True:
        read_kuma()
        read_weather()
        write_snapshot()

        next_tick += INTERVAL
        now_mono = time.monotonic()
        if next_tick < now_mono:
            next_tick = now_mono + INTERVAL
        time.sleep(max(0.2, next_tick - now_mono))


if __name__ == "__main__":
    main()
