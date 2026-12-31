#!/usr/bin/env python3
"""Gestione Sveglie (persistenti) e Timer (in RAM) condivisa tra server.py e events.py."""

import contextlib
import fcntl
import json
import os
import re
import sys
import tempfile
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_DIR = APP_DIR.parent
sys.path.insert(0, str(PROJECT_DIR))
sys.path.insert(0, str(APP_DIR))

from audio.manager_client import send_command
import i18n
import sounds_api

SETTINGS_FILE = APP_DIR / "settings.json"
STATE_DIR = Path("/tmp/wallclock")
STATE_FILE = STATE_DIR / "alarms-state.json"
LOCK_FILE = STATE_DIR / "alarms.lock"

MAX_JSON_SIZE = 16_384
MAX_ALARMS = 12
RING_AUTO_STOP_SECONDS = 300  # Spegnimento automatico di sicurezza dopo 5 minuti
TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")

DAY_NAMES_SHORT = ("Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom")


def _default_state():
    return {
        "timer": {
            "status": "idle",
            "label": "Timer",
            "duration_seconds": 0,
            "remaining_seconds": 0,
            "end_epoch": None,
            "sound": {"type": "default"},
        },
        "snooze": None,
        "ringing": None,
        "last_triggered": {},
    }


@contextlib.contextmanager
def state_lock():
    """Lock inter-processo in /tmp/wallclock per sincronizzare web e events."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    with LOCK_FILE.open("a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_handle.fileno(), fcntl.LOCK_UN)


def _atomic_write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            prefix=f".{path.name}-",
            suffix=".tmp",
            dir=path.parent,
            delete=False,
        ) as handle:
            temporary = Path(handle.name)
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def load_runtime_state():
    state = _default_state()
    try:
        raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            if isinstance(raw.get("timer"), dict):
                state["timer"].update(raw["timer"])
            if isinstance(raw.get("snooze"), dict):
                state["snooze"] = raw["snooze"]
            if isinstance(raw.get("ringing"), dict):
                state["ringing"] = raw["ringing"]
            if isinstance(raw.get("last_triggered"), dict):
                state["last_triggered"] = raw["last_triggered"]
    except (OSError, json.JSONDecodeError):
        pass
    return state


def save_runtime_state(state):
    _atomic_write_json(STATE_FILE, state)


def _read_settings():
    return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))


def _write_settings(config):
    _atomic_write_json(SETTINGS_FILE, config)


def _clean_sound_spec(spec, check_exists=True):
    if not isinstance(spec, dict):
        return {"type": "default"}
    sound_type = str(spec.get("type", "default")).strip().lower()
    if sound_type in ("default", "silent", ""):
        return {"type": "default"}
    if sound_type == "pattern":
        path = sounds_api._safe_pattern_path(spec.get("path", "")) if check_exists else str(spec.get("path", ""))
        return {"type": "pattern", "path": path}
    if sound_type == "midi":
        path = sounds_api._safe_midi_path(spec.get("path", "")) if check_exists else str(spec.get("path", ""))
        return {"type": "midi", "path": path}
    raise ValueError(i18n.t("errors.alarm_sound_type_invalid", type=sound_type))


def _normalize_alarm_entry(entry):
    if not isinstance(entry, dict):
        return None
    time_val = str(entry.get("time") or "").strip()
    if not TIME_RE.fullmatch(time_val):
        return None
    alarm_id = str(entry.get("id") or "").strip() or uuid.uuid4().hex[:8]
    label = str(entry.get("label") or "").strip()[:60] or "Sveglia"
    days_raw = entry.get("days")
    days = []
    if isinstance(days_raw, list):
        for item in days_raw:
            try:
                day = int(item)
                if 0 <= day <= 6 and day not in days:
                    days.append(day)
            except (TypeError, ValueError):
                pass
    days.sort()
    try:
        snooze = int(entry.get("snooze_minutes", 5))
    except (TypeError, ValueError):
        snooze = 5
    snooze = max(1, min(30, snooze))
    try:
        sound = _clean_sound_spec(entry.get("sound"), check_exists=False)
    except ValueError:
        sound = {"type": "default"}
    return {
        "id": alarm_id,
        "label": label,
        "time": time_val,
        "days": days,
        "enabled": bool(entry.get("enabled", True)),
        "snooze_minutes": snooze,
        "sound": sound,
    }


def load_alarms():
    try:
        config = _read_settings()
    except (OSError, json.JSONDecodeError):
        return []
    raw_list = config.get("alarms")
    if not isinstance(raw_list, list):
        return []
    alarms = []
    for item in raw_list:
        clean = _normalize_alarm_entry(item)
        if clean:
            alarms.append(clean)
    alarms.sort(key=lambda a: (a["time"], a["label"].casefold()))
    return alarms


def save_alarms(alarms):
    config = _read_settings()
    config["alarms"] = alarms
    _write_settings(config)


def compute_next_alarm(alarms, now=None):
    """Calcola la prossima occorrenza tra tutte le sveglie abilitate."""
    current = now if now is not None else datetime.now()
    best_dt = None
    best_alarm = None

    for alarm in alarms:
        if not alarm.get("enabled"):
            continue
        hour, minute = (int(part) for part in alarm["time"].split(":"))
        days = alarm.get("days") or []

        for offset in range(8):
            candidate_date = current.date() + timedelta(days=offset)
            candidate_dt = datetime(
                candidate_date.year,
                candidate_date.month,
                candidate_date.day,
                hour,
                minute,
            )
            if candidate_dt <= current:
                continue
            if days and candidate_dt.weekday() not in days:
                continue
            if best_dt is None or candidate_dt < best_dt:
                best_dt = candidate_dt
                best_alarm = alarm
            break

    if best_dt is None or best_alarm is None:
        return None

    delta_days = (best_dt.date() - current.date()).days
    if delta_days == 0:
        day_label = i18n.t("days.today")
    elif delta_days == 1:
        day_label = i18n.t("days.tomorrow")
    else:
        day_label = i18n.t(f"days.short_{best_dt.weekday()}")

    return {
        "id": best_alarm["id"],
        "label": best_alarm["label"],
        "time": best_alarm["time"],
        "day_label": day_label,
        "day_offset": delta_days,
        "weekday": best_dt.weekday(),
        "iso": best_dt.isoformat(timespec="minutes"),
    }


def format_status_snapshot(include_options=False):
    with state_lock():
        alarms = load_alarms()
        state = load_runtime_state()

    now_epoch = time.time()
    timer = dict(state["timer"])
    if timer.get("status") == "running" and timer.get("end_epoch"):
        rem = max(0, int(round(float(timer["end_epoch"]) - now_epoch)))
        timer["remaining_seconds"] = rem
    else:
        timer["remaining_seconds"] = max(0, int(timer.get("remaining_seconds") or 0))

    snooze = None
    if isinstance(state.get("snooze"), dict) and state["snooze"].get("trigger_epoch"):
        rem = max(0, int(round(float(state["snooze"]["trigger_epoch"]) - now_epoch)))
        snooze = {
            **state["snooze"],
            "remaining_seconds": rem,
        }

    ringing = None
    if isinstance(state.get("ringing"), dict):
        expires = float(state["ringing"].get("expires_epoch") or 0)
        if expires <= 0 or now_epoch < expires:
            ringing = {
                **state["ringing"],
                "remaining_auto_stop_seconds": max(0, int(round(expires - now_epoch))) if expires else 0,
            }

    result = {
        "ok": True,
        "alarms": alarms,
        "next_alarm": compute_next_alarm(alarms),
        "timer": timer,
        "snooze": snooze,
        "ringing": ringing,
    }

    if include_options:
        result["patterns"] = sounds_api._list_available_patterns()
        result["midis"] = sounds_api._list_available_midis()

    return result


def save_alarm(payload):
    if not isinstance(payload, dict):
        raise ValueError(i18n.t("errors.json_invalid"))

    time_val = str(payload.get("time") or "").strip()
    if not TIME_RE.fullmatch(time_val):
        raise ValueError(i18n.t("errors.alarm_time_invalid"))

    label = str(payload.get("label") or "").strip()[:60] or i18n.t("ring_overlay.default_alarm")
    days_raw = payload.get("days", [])
    if not isinstance(days_raw, list):
        raise ValueError(i18n.t("errors.alarm_days_invalid"))
    days = []
    for item in days_raw:
        try:
            day = int(item)
        except (TypeError, ValueError) as error:
            raise ValueError(i18n.t("errors.alarm_day_invalid")) from error
        if not (0 <= day <= 6):
            raise ValueError(i18n.t("errors.alarm_day_range"))
        if day not in days:
            days.append(day)
    days.sort()

    try:
        snooze = int(payload.get("snooze_minutes", 5))
    except (TypeError, ValueError) as error:
        raise ValueError(i18n.t("errors.alarm_snooze_invalid")) from error
    if not (1 <= snooze <= 30):
        raise ValueError(i18n.t("errors.alarm_snooze_range"))

    sound = _clean_sound_spec(payload.get("sound"), check_exists=True)
    enabled = bool(payload.get("enabled", True))
    req_id = str(payload.get("id") or "").strip()

    with state_lock():
        alarms = load_alarms()
        existing_idx = next((i for i, a in enumerate(alarms) if a["id"] == req_id), None) if req_id else None

        if existing_idx is None:
            if len(alarms) >= MAX_ALARMS:
                raise ValueError(i18n.t("errors.alarm_max_reached", max=MAX_ALARMS))
            alarm_id = uuid.uuid4().hex[:8]
            entry = {
                "id": alarm_id,
                "label": label,
                "time": time_val,
                "days": days,
                "enabled": enabled,
                "snooze_minutes": snooze,
                "sound": sound,
            }
            alarms.append(entry)
        else:
            entry = {
                "id": req_id,
                "label": label,
                "time": time_val,
                "days": days,
                "enabled": enabled,
                "snooze_minutes": snooze,
                "sound": sound,
            }
            alarms[existing_idx] = entry

        alarms.sort(key=lambda a: (a["time"], a["label"].casefold()))
        save_alarms(alarms)

        # Se la sveglia è stata modificata, azzera last_triggered per quel minuto
        state = load_runtime_state()
        state["last_triggered"].pop(entry["id"], None)
        save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def toggle_alarm(payload):
    alarm_id = str(payload.get("id") or "").strip()
    if not alarm_id:
        raise ValueError(i18n.t("errors.alarm_id_missing"))
    enabled = bool(payload.get("enabled", False))

    with state_lock():
        alarms = load_alarms()
        found = False
        for alarm in alarms:
            if alarm["id"] == alarm_id:
                alarm["enabled"] = enabled
                found = True
                break
        if not found:
            raise ValueError(i18n.t("errors.alarm_not_found"))
        save_alarms(alarms)

        if not enabled:
            state = load_runtime_state()
            if isinstance(state.get("snooze"), dict) and state["snooze"].get("alarm_id") == alarm_id:
                state["snooze"] = None
            save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def delete_alarm(payload):
    alarm_id = str(payload.get("id") or "").strip()
    if not alarm_id:
        raise ValueError(i18n.t("errors.alarm_id_missing"))

    with state_lock():
        alarms = load_alarms()
        new_alarms = [a for a in alarms if a["id"] != alarm_id]
        if len(new_alarms) == len(alarms):
            raise ValueError(i18n.t("errors.alarm_not_found"))
        save_alarms(new_alarms)

        state = load_runtime_state()
        state["last_triggered"].pop(alarm_id, None)
        if isinstance(state.get("snooze"), dict) and state["snooze"].get("alarm_id") == alarm_id:
            state["snooze"] = None
        save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def start_timer(payload):
    try:
        duration = int(payload.get("duration_seconds", 0))
    except (TypeError, ValueError) as error:
        raise ValueError(i18n.t("errors.timer_duration_invalid")) from error
    if not (1 <= duration <= 86400):
        raise ValueError(i18n.t("errors.timer_duration_range"))

    label = str(payload.get("label") or "").strip()[:60] or i18n.t("ring_overlay.default_timer")
    sound = _clean_sound_spec(payload.get("sound"), check_exists=True)
    now_epoch = time.time()

    with state_lock():
        state = load_runtime_state()
        state["timer"] = {
            "status": "running",
            "label": label,
            "duration_seconds": duration,
            "remaining_seconds": duration,
            "end_epoch": now_epoch + duration,
            "sound": sound,
        }
        save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def pause_timer():
    now_epoch = time.time()
    with state_lock():
        state = load_runtime_state()
        timer = state["timer"]
        if timer.get("status") != "running":
            raise ValueError(i18n.t("errors.timer_not_running"))
        rem = max(1, int(round(float(timer.get("end_epoch") or now_epoch) - now_epoch)))
        timer["status"] = "paused"
        timer["remaining_seconds"] = rem
        timer["end_epoch"] = None
        save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def resume_timer():
    now_epoch = time.time()
    with state_lock():
        state = load_runtime_state()
        timer = state["timer"]
        if timer.get("status") != "paused":
            raise ValueError(i18n.t("errors.timer_not_paused"))
        rem = max(1, int(timer.get("remaining_seconds") or 1))
        timer["status"] = "running"
        timer["end_epoch"] = now_epoch + rem
        save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def cancel_timer():
    with state_lock():
        state = load_runtime_state()
        state["timer"] = _default_state()["timer"]
        save_runtime_state(state)

    return format_status_snapshot(include_options=False)


def dismiss_ringing():
    with state_lock():
        state = load_runtime_state()
        state["ringing"] = None
        save_runtime_state(state)

    try:
        send_command("stop_alarm_sound")
    except Exception:
        pass

    return format_status_snapshot(include_options=False)


def snooze_ringing(payload=None):
    payload = payload if isinstance(payload, dict) else {}
    now_epoch = time.time()

    with state_lock():
        state = load_runtime_state()
        ringing = state.get("ringing")
        if not isinstance(ringing, dict):
            raise ValueError(i18n.t("errors.ringing_none"))

        kind = ringing.get("kind", "alarm")
        if kind == "timer":
            minutes = int(payload.get("minutes", 1))
            minutes = max(1, min(30, minutes))
            state["timer"] = {
                "status": "running",
                "label": ringing.get("label") or "Timer",
                "duration_seconds": minutes * 60,
                "remaining_seconds": minutes * 60,
                "end_epoch": now_epoch + minutes * 60,
                "sound": ringing.get("sound") or {"type": "default"},
            }
            state["ringing"] = None
        else:
            minutes = int(payload.get("minutes") or ringing.get("snooze_minutes") or 5)
            minutes = max(1, min(30, minutes))
            state["snooze"] = {
                "alarm_id": ringing.get("id") or "",
                "label": ringing.get("label") or "Sveglia",
                "sound": ringing.get("sound") or {"type": "default"},
                "snooze_minutes": minutes,
                "trigger_epoch": now_epoch + minutes * 60,
            }
            state["ringing"] = None

        save_runtime_state(state)

    try:
        send_command("stop_alarm_sound")
    except Exception:
        pass

    return format_status_snapshot(include_options=False)


def cancel_snooze():
    with state_lock():
        state = load_runtime_state()
        state["snooze"] = None
        save_runtime_state(state)
    return format_status_snapshot(include_options=False)


def test_alarm_sound(payload):
    kind = str(payload.get("kind", "alarm")).strip().lower()
    if kind not in ("alarm", "timer"):
        kind = "alarm"
    spec = _clean_sound_spec(payload.get("sound"), check_exists=False)
    return send_command("preview_sound", spec=spec, event=kind)


def read_json(handler):
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except (TypeError, ValueError) as error:
        raise ValueError(i18n.t("errors.request_size_invalid")) from error
    if length == 0:
        return {}
    if length < 0 or length > MAX_JSON_SIZE:
        raise ValueError(i18n.t("errors.request_size_invalid"))
    payload = json.loads(handler.rfile.read(length))
    if not isinstance(payload, dict):
        raise ValueError(i18n.t("errors.json_invalid"))
    return payload


def handle_get(handler, parsed):
    if parsed.path == "/api/alarms/status":
        include_options = "full=1" in (parsed.query or "")
        return format_status_snapshot(include_options=include_options)
    return None


def handle_post(handler, parsed):
    payload = read_json(handler)
    if parsed.path == "/api/alarms/save":
        return save_alarm(payload)
    if parsed.path == "/api/alarms/toggle":
        return toggle_alarm(payload)
    if parsed.path == "/api/alarms/delete":
        return delete_alarm(payload)
    if parsed.path == "/api/alarms/dismiss":
        return dismiss_ringing()
    if parsed.path == "/api/alarms/snooze":
        return snooze_ringing(payload)
    if parsed.path == "/api/alarms/cancel-snooze":
        return cancel_snooze()
    if parsed.path == "/api/alarms/test":
        return test_alarm_sound(payload)
    if parsed.path == "/api/timers/start":
        return start_timer(payload)
    if parsed.path == "/api/timers/pause":
        return pause_timer()
    if parsed.path == "/api/timers/resume":
        return resume_timer()
    if parsed.path == "/api/timers/cancel":
        return cancel_timer()
    return None
