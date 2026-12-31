#!/usr/bin/env python3
"""Gestione leggera della localizzazione (i18n) per WallClock in Python puro.

Carica automaticamente tutti i dizionari JSON presenti in ``app/i18n/``:
per aggiungere una nuova lingua in futuro è sufficiente aggiungere un file
``<codice>.json`` con la sezione ``_meta`` senza modificare il codice.
"""

import json
import re
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
I18N_DIR = APP_DIR / "i18n"
SETTINGS_FILE = APP_DIR / "settings.json"

DEFAULT_LANGUAGE = "en"
LANG_CODE_RE = re.compile(r"^[a-z]{2}(?:-[a-z0-9]{2,8})?$")

# Cache in memoria indicizzata per codice lingua: code -> (mtime, dict)
_CACHE = {}


def _deep_merge(base, override):
    """Unisce ricorsivamente due dizionari senza mutare gli originali."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_raw_file(code):
    """Legge e mette in cache un singolo file di traduzione JSON."""
    path = I18N_DIR / f"{code}.json"
    if not path.is_file():
        return None
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None

    cached = _CACHE.get(code)
    if cached and cached[0] == mtime:
        return cached[1]

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    if not isinstance(data, dict):
        return None

    _CACHE[code] = (mtime, data)
    return data


def list_languages():
    """Restituisce l'elenco ordinato delle lingue disponibili in app/i18n/."""
    if not I18N_DIR.is_dir():
        return []

    items = []
    for path in sorted(I18N_DIR.glob("*.json")):
        code = path.stem.lower()
        if not LANG_CODE_RE.fullmatch(code):
            continue
        data = _load_raw_file(code)
        if not data:
            continue
        meta = data.get("_meta") if isinstance(data.get("_meta"), dict) else {}
        items.append({
            "code": code,
            "name": str(meta.get("name") or code.upper()),
            "native_name": str(meta.get("native_name") or meta.get("name") or code.upper()),
            "locale": str(meta.get("locale") or code),
        })

    # Mantiene inglese per primo come default internazionale, poi ordine alfabetico per codice
    items.sort(key=lambda item: (0 if item["code"] == DEFAULT_LANGUAGE else 1, item["code"]))
    return items


def available_codes():
    """Restituisce l'insieme dei codici lingua validi presenti su disco."""
    return {item["code"] for item in list_languages()}


def resolve_language_code(config=None):
    """Risolve il codice lingua attivo dal dizionario di settings.json."""
    codes = available_codes()
    fallback = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in codes else (next(iter(sorted(codes)), DEFAULT_LANGUAGE))

    if not isinstance(config, dict):
        return fallback

    raw = config.get("language")
    if isinstance(raw, dict):
        candidate = str(raw.get("code") or "").strip().lower()
    elif isinstance(raw, str):
        candidate = raw.strip().lower()
    else:
        candidate = ""

    if candidate in codes:
        return candidate
    return fallback


def get_active_language():
    """Legge la lingua attiva direttamente da app/settings.json."""
    try:
        config = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        config = None
    return resolve_language_code(config)


def get_bundle(lang_code=None):
    """Restituisce metadati, elenco lingue e messaggi uniti con fallback su inglese."""
    codes = available_codes()
    if lang_code is None:
        code = get_active_language()
    else:
        candidate = str(lang_code).strip().lower()
        code = candidate if candidate in codes else resolve_language_code(None)

    base_data = _load_raw_file(DEFAULT_LANGUAGE) or {}
    lang_data = _load_raw_file(code) or {}

    base_messages = {k: v for k, v in base_data.items() if k != "_meta"}
    lang_messages = {k: v for k, v in lang_data.items() if k != "_meta"}
    messages = _deep_merge(base_messages, lang_messages) if code != DEFAULT_LANGUAGE else base_messages

    meta = lang_data.get("_meta") if isinstance(lang_data.get("_meta"), dict) else {}
    return {
        "code": code,
        "name": str(meta.get("name") or code.upper()),
        "native_name": str(meta.get("native_name") or meta.get("name") or code.upper()),
        "locale": str(meta.get("locale") or code),
        "available": list_languages(),
        "messages": messages,
    }


def _lookup(messages, key):
    """Risolve una chiave gerarchica separata da punti (es. 'errors.invalid_json')."""
    current = messages
    for part in str(key).split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current if isinstance(current, str) else None


def t(key, lang=None, **kwargs):
    """Traduce una chiave nella lingua attiva (o specificata) con sostituzione segnaposto."""
    bundle = get_bundle(lang)
    text = _lookup(bundle["messages"], key)
    if text is None:
        return str(key)
    if kwargs:
        for name, value in kwargs.items():
            text = text.replace("{" + str(name) + "}", str(value))
    return text


def render_client_bootstrap(lang_code=None):
    """Genera lo snippet HTML da iniettare in <head> per avere i18n sincrono senza FOUC."""
    bundle = get_bundle(lang_code)
    serialized = json.dumps(bundle, ensure_ascii=False).replace("</", "<\\/")
    return f"<script>window.__WALLCLOCK_I18N__ = {serialized};</script>\n  <script src=\"/i18n.js\"></script>"
