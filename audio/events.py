#!/usr/bin/env python3
"""Gestione degli eventi orari e degli allarmi Uptime Kuma di WallClock."""

import json
import logging
import sys
import time
import threading

from datetime import datetime, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
APP_DIR = BASE_DIR.parent / "app"
sys.path.insert(0, str(APP_DIR))

from manager_client import send_command
import alarms_api
import kuma_utils

CONFIG_FILE = BASE_DIR / "config.json"
DISPLAY_CONFIG_FILE = APP_DIR / "settings.json"
DATA_FILE = Path("/tmp/wallclock/data.json")
STATE_FILE = Path("/tmp/wallclock/audio/events-state.json")

LOOP_INTERVAL = 1
KUMA_POLL_INTERVAL = 5
DOWN_REMINDER_INTERVAL = 30
ALARM_RING_RETRY_PAUSE = 1.5

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def load_config():
    with CONFIG_FILE.open(encoding="utf-8") as file:
        return json.load(file)

def display_is_on(now):
    try:
        with DISPLAY_CONFIG_FILE.open(encoding="utf-8") as file:
            display = json.load(file).get("display", {})

        if display.get("mode") == "always":
            return True

        on_time = datetime.strptime(display["on_time"], "%H:%M").time()
        off_time = datetime.strptime(display["off_time"], "%H:%M").time()
        current_time = now.time()

        if on_time < off_time:
            return on_time <= current_time < off_time

        return current_time >= on_time or current_time < off_time

    except (OSError, KeyError, ValueError, json.JSONDecodeError):
        return False

def load_data():
    try:
        with DATA_FILE.open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return None


def load_state():
    try:
        with STATE_FILE.open(encoding="utf-8") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError):
        return None


def save_state(statuses):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_FILE.with_suffix(".tmp")

    with temporary.open("w", encoding="utf-8") as file:
        json.dump(statuses, file)

    temporary.replace(STATE_FILE)


def get_statuses(data):
    kuma = data.get("uptime_kuma") or {}

    if not kuma.get("available"):
        return None

    services = kuma.get("services", [])
    return {
        str(service["id"]): service["status"].lower()
        for service in services
        if "id" in service and "status" in service
    }


def check_transitions(current, previous, config, acked_ids=None):
    acked = acked_ids or set()
    triggered_down = False

    for service_id, status in current.items():
        old_status = previous.get(service_id)

        if old_status is None or old_status == status:
            continue

        if old_status in ("up", "pending") and status == "down":
            if service_id in acked:
                logging.info("Monitor %s: DOWN già riconosciuto (Acknowledge).", service_id)
                continue
            logging.warning("Monitor %s: UP -> DOWN", service_id)
            triggered_down = True
            if config.get("uptime_kuma_down", False):
                send_command("play_event", event="down")

        elif status == "pending" and old_status != "pending":
            logging.info(
                "Monitor %s: %s -> PENDING",
                service_id,
                old_status.upper(),
            )
            if config.get("uptime_kuma_pending", False):
                send_command("play_event", event="pending")

    return triggered_down

def alarm_takes_precedence_for_hour(target):
    """Restituisce True se una sveglia o un timer ha precedenza sul segnale orario."""
    try:
        hm = target.strftime("%H:%M")
        weekday = target.weekday()
        with alarms_api.state_lock():
            state = alarms_api.load_runtime_state()
            if isinstance(state.get("ringing"), dict):
                return True
            for alarm in alarms_api.load_alarms():
                if not alarm.get("enabled") or alarm.get("time") != hm:
                    continue
                days = alarm.get("days") or []
                if not days or weekday in days:
                    return True
    except Exception:
        pass
    return False


def process_alarms_and_timers(audio_enabled, last_ring_attempt):
    """Controlla timer, snooze, sveglie programmate e auto-stop di sicurezza (5 min)."""
    now_dt = datetime.now()
    now_epoch = time.time()
    now_hm = now_dt.strftime("%H:%M")
    now_minute_key = now_dt.strftime("%Y-%m-%d %H:%M")
    weekday = now_dt.weekday()

    ringing_to_play = None
    should_stop_sound = False
    new_trigger = False

    with alarms_api.state_lock():
        state = alarms_api.load_runtime_state()
        alarms = alarms_api.load_alarms()
        state_changed = False
        alarms_changed = False

        # 1. Spegnimento automatico di sicurezza dopo 5 minuti
        ringing = state.get("ringing")
        if isinstance(ringing, dict):
            expires = float(ringing.get("expires_epoch") or 0)
            if expires and now_epoch >= expires:
                logging.info(
                    "Spegnimento automatico di sicurezza (5 min) per %s '%s'.",
                    ringing.get("kind", "alarm"),
                    ringing.get("label", ""),
                )
                state["ringing"] = None
                state_changed = True
                should_stop_sound = True

        # 2. Scadenza timer
        timer = state["timer"]
        if timer.get("status") == "running" and timer.get("end_epoch") and now_epoch >= float(timer["end_epoch"]):
            label = timer.get("label") or "Timer"
            sound = timer.get("sound") or {"type": "default"}
            logging.info("Timer scaduto: %s", label)
            state["timer"] = alarms_api._default_state()["timer"]
            state["ringing"] = {
                "kind": "timer",
                "id": "timer",
                "label": label,
                "time_label": now_hm,
                "snooze_minutes": 1,
                "sound": sound,
                "started_epoch": now_epoch,
                "expires_epoch": now_epoch + alarms_api.RING_AUTO_STOP_SECONDS,
            }
            state_changed = True
            new_trigger = True

        # 3. Scadenza snooze
        snooze = state.get("snooze")
        if isinstance(snooze, dict) and snooze.get("trigger_epoch") and now_epoch >= float(snooze["trigger_epoch"]):
            label = snooze.get("label") or "Sveglia"
            sound = snooze.get("sound") or {"type": "default"}
            logging.info("Snooze terminato: %s", label)
            state["snooze"] = None
            state["ringing"] = {
                "kind": "alarm",
                "id": snooze.get("alarm_id") or "",
                "label": label,
                "time_label": now_hm,
                "snooze_minutes": int(snooze.get("snooze_minutes") or 5),
                "sound": sound,
                "started_epoch": now_epoch,
                "expires_epoch": now_epoch + alarms_api.RING_AUTO_STOP_SECONDS,
            }
            state_changed = True
            new_trigger = True

        # 4. Trigger sveglie programmate (suonano sempre, indipendentemente dalla fascia display)
        last_triggered = state.get("last_triggered") or {}
        for alarm in alarms:
            if not alarm.get("enabled") or alarm.get("time") != now_hm:
                continue
            days = alarm.get("days") or []
            if days and weekday not in days:
                continue
            if last_triggered.get(alarm["id"]) == now_minute_key:
                continue

            logging.info("Sveglia attivata: %s (%s)", alarm["label"], alarm["time"])
            last_triggered[alarm["id"]] = now_minute_key
            state["last_triggered"] = last_triggered
            state["snooze"] = None
            state["ringing"] = {
                "kind": "alarm",
                "id": alarm["id"],
                "label": alarm["label"],
                "time_label": alarm["time"],
                "snooze_minutes": int(alarm.get("snooze_minutes") or 5),
                "sound": alarm.get("sound") or {"type": "default"},
                "started_epoch": now_epoch,
                "expires_epoch": now_epoch + alarms_api.RING_AUTO_STOP_SECONDS,
            }
            state_changed = True
            new_trigger = True

            # Sveglia "Una volta": si disattiva automaticamente dopo aver suonato
            if not days:
                alarm["enabled"] = False
                alarms_changed = True
            break

        if alarms_changed:
            alarms_api.save_alarms(alarms)
        if state_changed:
            alarms_api.save_runtime_state(state)

        if isinstance(state.get("ringing"), dict):
            ringing_to_play = dict(state["ringing"])

    if should_stop_sound:
        send_command("stop_alarm_sound")

    if ringing_to_play and audio_enabled:
        now_mono = time.monotonic()
        if new_trigger or (now_mono - last_ring_attempt >= ALARM_RING_RETRY_PAUSE):
            status_info = send_command("status")
            is_ringing_now = status_info.get("playing") == "alarm_ring"
            has_kuma_alert = bool(status_info.get("alerts")) or status_info.get("playing") == "alert"
            if not is_ringing_now and not has_kuma_alert:
                send_command(
                    "play_alarm_sound",
                    kind=ringing_to_play.get("kind", "alarm"),
                    spec=ringing_to_play.get("sound") or {"type": "default"},
                )
                return now_mono
    return last_ring_attempt


def schedule_hourly_chime(target):
    delay = (target - datetime.now()).total_seconds()

    if delay <= 0:
        return

    def ring():
        try:
            current_config = load_config()
            if (
                current_config.get("enabled", False)
                and current_config.get("hourly_chime", False)
                and display_is_on(target)
            ):
                if alarm_takes_precedence_for_hour(target):
                    logging.info("Suoneria oraria (%02d:00) saltata: sveglia/timer prioritario.", target.hour)
                    return
                logging.info("Suoneria oraria programmata (%02d:00).", target.hour)
                send_command("play_event", event="hourly", hour=target.hour)
        except Exception:
            logging.exception("Errore durante la suoneria oraria.")

    timer = threading.Timer(delay, ring)
    timer.daemon = True
    timer.start()


def main():
    previous = None
    baseline_initialized = False
    last_chime = None
    last_down_reminder = None
    was_disabled = False
    last_kuma_poll = 0.0
    last_ring_attempt = 0.0

    logging.info("Gestione eventi WallClock avviata.")

    while True:
        try:
            config = load_config()
            audio_enabled = bool(config.get("enabled", False))

            # Sveglie e timer vengono controllati ogni secondo (leggeri, in RAM)
            last_ring_attempt = process_alarms_and_timers(audio_enabled, last_ring_attempt)

            if not audio_enabled:
                if not was_disabled:
                    logging.info("Sistema audio disabilitato: allarmi e suoneria sospesi.")
                    send_command("set_alerts", statuses=[])
                    send_command("stop_alarm_sound")
                    previous = None
                    baseline_initialized = False
                    last_down_reminder = None
                    was_disabled = True
                time.sleep(LOOP_INTERVAL)
                continue

            if was_disabled:
                logging.info("Sistema audio riattivato.")
                was_disabled = False

            now_mono = time.monotonic()
            if now_mono - last_kuma_poll < KUMA_POLL_INTERVAL:
                time.sleep(LOOP_INTERVAL)
                continue
            last_kuma_poll = now_mono

            now = datetime.now()

            if config.get("hourly_chime", False):
                next_hour = now.replace(
                    minute=0, second=0, microsecond=0
                ) + timedelta(hours=1)

                hour_key = next_hour.strftime("%Y-%m-%d-%H")

                if last_chime != hour_key:
                    schedule_hourly_chime(next_hour)
                    last_chime = hour_key

            data = load_data()

            if data is not None:
                current = get_statuses(data)

                if current is not None:
                    ack_info = kuma_utils.sync_and_get_kuma_alerts(data)
                    acked_ids = set(ack_info.get("acknowledged_ids") or [])
                    has_unacked_down = any(
                        status == "down" and sid not in acked_ids
                        for sid, status in current.items()
                    )
                    has_pending = any(
                        status == "pending" for status in current.values()
                    )

                    effective_alerts = []
                    if has_unacked_down:
                        effective_alerts.append("down")
                    if has_pending:
                        effective_alerts.append("pending")

                    send_command("set_alerts", statuses=effective_alerts)

                    triggered_down = False
                    if not baseline_initialized:
                        previous = current
                        save_state(previous)
                        baseline_initialized = True
                        logging.info(
                            "Stato iniziale Uptime Kuma acquisito senza allarmi."
                        )
                    else:
                        triggered_down = check_transitions(
                            current,
                            previous,
                            config,
                            acked_ids=acked_ids,
                        )
                        if current != previous:
                            previous = current
                            save_state(previous)

                    if has_unacked_down:
                        reminder_now = time.monotonic()

                        if triggered_down or last_down_reminder is None:
                            last_down_reminder = reminder_now

                        elif reminder_now - last_down_reminder >= DOWN_REMINDER_INTERVAL:
                            if config.get("uptime_kuma_down", False):
                                status_info = send_command("status")
                                down_running = (
                                    status_info.get("playing") == "alert"
                                    and status_info.get("event") == "down"
                                )
                                if not down_running:
                                    logging.warning("Almeno un monitor è ancora DOWN: richiamo periodico.")
                                    send_command("play_event", event="down")
                                    last_down_reminder = reminder_now
                            else:
                                last_down_reminder = reminder_now

                    else:
                        last_down_reminder = None
                else:
                    # Se Uptime Kuma è disabilitato o non configurato, azzera gli allarmi attivi
                    kuma = data.get("uptime_kuma") or {}
                    if not kuma.get("enabled", True) or not kuma.get("configured", True):
                        kuma_utils.clear_ack_state()
                        if baseline_initialized or last_down_reminder is not None:
                            send_command("set_alerts", statuses=[])
                            previous = None
                            baseline_initialized = False
                            last_down_reminder = None
                            logging.info(
                                "Monitoraggio Uptime Kuma disabilitato o non configurato: allarmi azzerati."
                            )

        except Exception:
            logging.exception("Errore durante il controllo degli eventi.")

        time.sleep(LOOP_INTERVAL)


if __name__ == "__main__":
    main()
