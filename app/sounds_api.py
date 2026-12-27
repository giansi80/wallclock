#!/usr/bin/env python3
"""API per la personalizzazione dei suoni di WallClock (default e per singola ora)."""

import json
import os
import sys
import tempfile
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from audio.audio import bluetooth_available, bluetooth_enabled_for_config, load_config
from audio.manager_client import send_command
from audio.pattern_parser import PatternParseError, parse_pattern_file

CONFIG_FILE = PROJECT_DIR / "audio" / "config.json"
DISPLAY_SETTINGS_FILE = PROJECT_DIR / "app" / "settings.json"
PATTERNS_ROOT = PROJECT_DIR / "audio" / "media" / "patterns"
MIDI_ROOT = PROJECT_DIR / "audio" / "media" / "midi"

MAX_JSON_SIZE = 32_768
EVENT_KEYS = ("hourly", "pending", "down")
ALLOWED_TYPES = ("default", "silent", "pattern", "midi")


def _default_sounds():
    return {
        "defaults": {
            "hourly": {"type": "default"},
            "pending": {"type": "default"},
            "down": {"type": "default"},
        },
        "hourly_overrides": {},
    }


def _safe_pattern_path(filename):
    if not isinstance(filename, str) or not filename.strip() or "\\" in filename:
        raise ValueError("Nome file pattern non valido.")
    req = Path(filename)
    if req.is_absolute() or len(req.parts) != 1 or req.name in (".", ".."):
        raise ValueError("Percorso pattern non valido.")
    if (PATTERNS_ROOT / req.name).is_symlink():
        raise ValueError("I collegamenti simbolici non sono consentiti.")
    root = PATTERNS_ROOT.resolve(strict=True)
    try:
        target = (root / req.name).resolve(strict=True)
    except FileNotFoundError as error:
        raise ValueError(f"File pattern non trovato: {req.name}") from error
    if target.parent != root or not target.is_file():
        raise ValueError("File pattern non trovato.")
    if target.suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")
    parse_pattern_file(target)
    return req.name


def _safe_midi_path(relative):
    if not isinstance(relative, str) or not relative.strip() or "\\" in relative:
        raise ValueError("Percorso MIDI non valido.")
    req = Path(relative)
    if req.is_absolute() or ".." in req.parts:
        raise ValueError("Percorso MIDI non consentito.")
    current = MIDI_ROOT
    for part in req.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("I collegamenti simbolici non sono consentiti.")
    root = MIDI_ROOT.resolve(strict=True)
    try:
        target = (root / req).resolve(strict=True)
    except FileNotFoundError as error:
        raise ValueError(f"File MIDI non trovato: {req.as_posix()}") from error
    if not target.is_relative_to(root) or not target.is_file():
        raise ValueError("File MIDI non trovato.")
    if target.suffix.lower() not in (".mid", ".midi"):
        raise ValueError("Sono ammessi soltanto file .mid e .midi.")
    return req.as_posix()


def _list_available_patterns():
    if not PATTERNS_ROOT.is_dir():
        return []
    root = PATTERNS_ROOT.resolve(strict=True)
    items = []
    for entry in root.iterdir():
        if entry.is_symlink() or not entry.is_file() or entry.suffix.lower() != ".txt":
            continue
        try:
            parsed = parse_pattern_file(entry)
            items.append({
                "path": entry.name,
                "name": parsed.name,
                "total_duration_ms": parsed.total_duration_ms,
                "has_chords": parsed.has_chords,
                "has_effects": parsed.has_effects,
            })
        except (PatternParseError, OSError):
            continue
    items.sort(key=lambda item: (item["name"].casefold(), item["path"].casefold()))
    return items


def _list_available_midis():
    if not MIDI_ROOT.is_dir():
        return []
    root = MIDI_ROOT.resolve(strict=True)
    items = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames
            if not (Path(dirpath) / d).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = Path(dirpath) / filename
            if candidate.is_symlink() or candidate.suffix.lower() not in (".mid", ".midi"):
                continue
            rel = candidate.resolve().relative_to(root).as_posix()
            items.append({
                "path": rel,
                "name": candidate.stem,
            })
    items.sort(key=lambda item: item["path"].casefold())
    return items


def _validate_spec(spec, label, check_exists=True):
    if not isinstance(spec, dict):
        raise ValueError(f"Configurazione suono non valida per {label}.")
    sound_type = str(spec.get("type", "")).strip().lower()
    if sound_type not in ALLOWED_TYPES:
        raise ValueError(f"Tipo suono non valido per {label}: '{sound_type}'.")

    if sound_type in ("default", "silent"):
        return {"type": sound_type}

    rel_path = spec.get("path", "")
    if sound_type == "pattern":
        if check_exists:
            clean_path = _safe_pattern_path(rel_path)
        else:
            clean_path = str(rel_path)
        return {"type": "pattern", "path": clean_path}

    if check_exists:
        clean_path = _safe_midi_path(rel_path)
    else:
        clean_path = str(rel_path)
    return {"type": "midi", "path": clean_path}


def _check_spec_warning(spec, label):
    sound_type = str(spec.get("type", "default")).lower()
    if sound_type == "pattern":
        try:
            _safe_pattern_path(spec.get("path", ""))
        except (OSError, ValueError, PatternParseError) as error:
            return f"{label}: pattern '{spec.get('path', '')}' non valido o mancante ({error}). Verrà usato il suono base."
    elif sound_type == "midi":
        try:
            _safe_midi_path(spec.get("path", ""))
        except (OSError, ValueError) as error:
            return f"{label}: MIDI '{spec.get('path', '')}' non valido o mancante ({error}). Verrà usato il suono base."
    return None


def _read_display_settings():
    try:
        data = json.loads(DISPLAY_SETTINGS_FILE.read_text(encoding="utf-8"))
        return data.get("display", {"mode": "schedule", "on_time": "07:00", "off_time": "22:00"})
    except (OSError, json.JSONDecodeError):
        return {"mode": "schedule", "on_time": "07:00", "off_time": "22:00"}


def _save_audio_config(config):
    """Salva atomicamente audio/config.json preservando i permessi del file."""
    try:
        mode = CONFIG_FILE.stat().st_mode & 0o777
    except OSError:
        mode = 0o644

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=".config-",
            suffix=".tmp",
            dir=CONFIG_FILE.parent,
            delete=False,
        ) as output:
            temporary = Path(output.name)
            json.dump(config, output, indent=2, ensure_ascii=False)
            output.write("\n")

        os.chmod(temporary, mode)
        os.replace(temporary, CONFIG_FILE)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def get_audio_settings():
    config = load_config()
    output_mode = str(config.get("output", "bluetooth")).strip().lower()
    if output_mode not in ("bluetooth", "buzzer"):
        output_mode = "bluetooth"

    device = str(config.get("bluetooth_device") or "").strip()
    bt_available = False
    try:
        bt_available = bluetooth_enabled_for_config(config)
    except Exception:
        bt_available = False

    return {
        "ok": True,
        "audio": {
            "enabled": bool(config.get("enabled", True)),
            "output": output_mode,
            "bluetooth_device": device,
            "volume": round(max(0.05, min(1.0, float(config.get("volume", 0.35)))), 2),
            "midi_gain": round(max(0.1, min(2.0, float(config.get("midi_gain", 0.8)))), 2),
            "hourly_chime": bool(config.get("hourly_chime", True)),
            "uptime_kuma_pending": bool(config.get("uptime_kuma_pending", True)),
            "uptime_kuma_down": bool(config.get("uptime_kuma_down", True)),
        },
        "bluetooth_available": bt_available,
    }


def save_audio_settings(payload):
    if not isinstance(payload, dict):
        raise ValueError("Payload JSON non valido.")

    output_mode = str(payload.get("output", "bluetooth")).strip().lower()
    if output_mode not in ("bluetooth", "buzzer"):
        raise ValueError("Modalità uscita audio non valida: usare 'bluetooth' oppure 'buzzer'.")

    try:
        volume = round(float(payload.get("volume", 0.35)), 2)
    except (TypeError, ValueError) as error:
        raise ValueError("Valore volume non valido.") from error
    if not (0.05 <= volume <= 1.0):
        raise ValueError("Il volume deve essere compreso tra 0.05 e 1.00.")

    try:
        midi_gain = round(float(payload.get("midi_gain", 0.8)), 2)
    except (TypeError, ValueError) as error:
        raise ValueError("Valore guadagno MIDI non valido.") from error
    if not (0.1 <= midi_gain <= 2.0):
        raise ValueError("Il guadagno MIDI deve essere compreso tra 0.10 e 2.00.")

    config = load_config()
    config["enabled"] = bool(payload.get("enabled", True))
    config["output"] = output_mode
    config["volume"] = volume
    config["midi_gain"] = midi_gain
    config["hourly_chime"] = bool(payload.get("hourly_chime", True))
    config["uptime_kuma_pending"] = bool(payload.get("uptime_kuma_pending", True))
    config["uptime_kuma_down"] = bool(payload.get("uptime_kuma_down", True))

    _save_audio_config(config)
    return get_audio_settings()


def get_sounds_settings():
    config = load_config()
    raw_sounds = config.get("sounds")
    sounds = _default_sounds()

    if isinstance(raw_sounds, dict):
        raw_defaults = raw_sounds.get("defaults")
        if isinstance(raw_defaults, dict):
            for key in EVENT_KEYS:
                if isinstance(raw_defaults.get(key), dict):
                    sounds["defaults"][key] = raw_defaults[key]
        raw_overrides = raw_sounds.get("hourly_overrides")
        if isinstance(raw_overrides, dict):
            clean_overrides = {}
            for hour_key, spec in raw_overrides.items():
                if str(hour_key).isdigit() and 0 <= int(hour_key) <= 23 and isinstance(spec, dict):
                    clean_overrides[str(int(hour_key))] = spec
            sounds["hourly_overrides"] = clean_overrides

    warnings = []
    event_labels = {
        "hourly": "Segnale orario predefinito",
        "pending": "Allarme PENDING",
        "down": "Allarme DOWN",
    }
    for key in EVENT_KEYS:
        warn = _check_spec_warning(sounds["defaults"][key], event_labels[key])
        if warn:
            warnings.append(warn)
    for hour_key in sorted(sounds["hourly_overrides"], key=int):
        warn = _check_spec_warning(
            sounds["hourly_overrides"][hour_key],
            f"Eccezione ore {int(hour_key):02d}:00",
        )
        if warn:
            warnings.append(warn)

    bt_available = False
    try:
        bt_available = bluetooth_enabled_for_config(config)
    except Exception:
        bt_available = False

    return {
        "ok": True,
        "sounds": sounds,
        "patterns": _list_available_patterns(),
        "midis": _list_available_midis(),
        "warnings": warnings,
        "bluetooth_available": bt_available,
        "audio_output": str(config.get("output", "bluetooth")).strip().lower(),
        "display": _read_display_settings(),
    }


def save_sounds_settings(payload):
    if not isinstance(payload, dict):
        raise ValueError("Payload JSON non valido.")

    raw_defaults = payload.get("defaults")
    if not isinstance(raw_defaults, dict):
        raise ValueError("Sezione 'defaults' mancante o non valida.")

    clean_defaults = {}
    for key in EVENT_KEYS:
        clean_defaults[key] = _validate_spec(raw_defaults.get(key), key, check_exists=True)

    raw_overrides = payload.get("hourly_overrides", {})
    if not isinstance(raw_overrides, dict):
        raise ValueError("Sezione 'hourly_overrides' non valida.")

    clean_overrides = {}
    for hour_key, spec in raw_overrides.items():
        if not isinstance(hour_key, str) or not hour_key.isdigit():
            raise ValueError(f"Ora non valida: '{hour_key}'.")
        hour_int = int(hour_key)
        if not (0 <= hour_int <= 23):
            raise ValueError(f"Ora fuori intervallo (0-23): {hour_int}.")
        validated = _validate_spec(spec, f"ore {hour_int:02d}:00", check_exists=True)
        # "default" come eccezione è ridondante: non lo salviamo.
        if validated["type"] != "default":
            clean_overrides[str(hour_int)] = validated

    config = load_config()
    config["sounds"] = {
        "defaults": clean_defaults,
        "hourly_overrides": clean_overrides,
    }

    _save_audio_config(config)

    return {"ok": True, "sounds": config["sounds"]}


def test_sound(payload):
    if not isinstance(payload, dict):
        raise ValueError("Payload JSON non valido.")
    event = str(payload.get("event", "hourly")).strip().lower()
    if event not in EVENT_KEYS:
        event = "hourly"
    spec = _validate_spec(payload.get("spec"), event, check_exists=False)
    return send_command("preview_sound", spec=spec, event=event)


def read_json(handler):
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except (TypeError, ValueError) as error:
        raise ValueError("Dimensione richiesta non valida.") from error

    if length <= 0 or length > MAX_JSON_SIZE:
        raise ValueError("Dimensione richiesta non valida.")

    payload = json.loads(handler.rfile.read(length))
    if not isinstance(payload, dict):
        raise ValueError("Formato JSON non valido.")
    return payload


def handle_get(handler, parsed):
    if parsed.path == "/api/sounds/settings":
        return get_sounds_settings()
    if parsed.path == "/api/audio/settings":
        return get_audio_settings()
    return None


def handle_post(handler, parsed):
    if parsed.path == "/api/sounds/settings":
        return save_sounds_settings(read_json(handler))
    if parsed.path == "/api/audio/settings":
        return save_audio_settings(read_json(handler))
    if parsed.path == "/api/sounds/test":
        return test_sound(read_json(handler))
    if parsed.path == "/api/sounds/stop":
        read_json(handler)
        return send_command("stop")
    return None
