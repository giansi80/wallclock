#!/usr/bin/env python3
"""Funzioni condivise per validare e risolvere la configurazione Uptime Kuma."""

import re
from urllib.parse import urlsplit, urlunsplit

# Accetta URL di status page come:
#   https://monitoring.esempio.it/status/general
#   https://esempio.it/kuma/status/general/
#   http://192.168.1.10:3001/status/my-page
_STATUS_PATH_RE = re.compile(r"^(.*?)/status/([^/?#]+)/*$")

# Inverte l'URL API legacy (es. /api/status-page/general) per retrocompatibilità
_LEGACY_API_PATH_RE = re.compile(r"^(.*?)/api/status-page/([^/?#]+)/*$")


def parse_status_page_url(raw_url):
    """Valida l'URL pubblico della status page e ricava gli endpoint API.

    Restituisce una tupla: (normalized_status_url, api_config_url, api_heartbeat_url).
    Solleva ValueError con un messaggio leggibile se l'URL non è valido.
    """
    if not isinstance(raw_url, str):
        raise ValueError("L'URL della status page deve essere una stringa.")

    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("Inserisci l'URL della status page pubblica di Uptime Kuma.")

    parts = urlsplit(cleaned)
    scheme = parts.scheme.lower()

    if scheme not in ("http", "https"):
        raise ValueError("L'URL deve iniziare con http:// oppure https://.")

    if not parts.hostname:
        raise ValueError("L'URL non contiene un hostname valido.")

    match = _STATUS_PATH_RE.match(parts.path)
    if not match:
        raise ValueError(
            "L'URL deve puntare a una status page pubblica (esempio: "
            "https://monitoring.esempio.it/status/general)."
        )

    base_path = match.group(1).rstrip("/")
    slug = match.group(2).strip()

    if not slug:
        raise ValueError("Lo slug della status page nell'URL non è valido.")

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

    Supporta la nuova sezione `uptime_kuma` e mantiene compatibilità di sola
    lettura con le vecchie chiavi `collector.kuma_config_url` e
    `collector.kuma_heartbeat_url`.
    """
    if "uptime_kuma" in config and isinstance(config["uptime_kuma"], dict):
        kuma = config["uptime_kuma"]
        enabled = bool(kuma.get("enabled", False))
        raw_url = str(kuma.get("status_page_url") or "").strip()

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
            }

        if not raw_url:
            return {
                "enabled": True,
                "configured": False,
                "status_page_url": "",
                "api_config_url": None,
                "api_heartbeat_url": None,
                "error": None,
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
            }
        except ValueError as exc:
            return {
                "enabled": True,
                "configured": False,
                "status_page_url": raw_url,
                "api_config_url": None,
                "api_heartbeat_url": None,
                "error": str(exc),
            }

    # Retrocompatibilità con la configurazione legacy nel blocco `collector`
    collector = config.get("collector") if isinstance(config.get("collector"), dict) else {}
    legacy_config_url = str(collector.get("kuma_config_url") or "").strip()
    legacy_heartbeat_url = str(collector.get("kuma_heartbeat_url") or "").strip()

    if legacy_config_url and legacy_heartbeat_url:
        return {
            "enabled": True,
            "configured": True,
            "status_page_url": _derive_status_url_from_api(legacy_config_url),
            "api_config_url": legacy_config_url,
            "api_heartbeat_url": legacy_heartbeat_url,
            "error": None,
        }

    return {
        "enabled": False,
        "configured": False,
        "status_page_url": "",
        "api_config_url": None,
        "api_heartbeat_url": None,
        "error": None,
    }
