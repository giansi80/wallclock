#!/usr/bin/env python3
"""Gestore centralizzato delle riproduzioni audio WallClock."""

import json
import logging
import os
import signal
import socketserver
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from audio.audio import bluetooth_available, bluetooth_enabled_for_config
from audio.pattern_parser import PatternParseError, parse_pattern_file

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.json"
SOCKET_PATH = "/run/wallclock-audio/manager.sock"
PYTHON = "/usr/bin/python3"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

lock = threading.RLock()
command_lock = threading.Lock()
active_process = None
active_kind = None
active_event = None
active_output = None
active_loop = False
active_alerts = set()


def load_config():
    with CONFIG_FILE.open(encoding="utf-8") as file:
        return json.load(file)


def stop_active(expected=None):
    global active_process, active_kind, active_event, active_output, active_loop

    with lock:
        if expected is not None and active_process is not expected:
            return False

        process = active_process
        active_process = None
        active_kind = None
        active_event = None
        active_output = None
        active_loop = False

    if process is None:
        return False

    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()

        logging.info("Riproduzione interrotta.")
    else:
        process.wait()

    return True


def start_process(command, kind, event=None, output=None, loop=False, check_bt=None):
    global active_process, active_kind, active_event, active_output, active_loop

    stop_active()

    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=None,
        start_new_session=True,
    )

    with lock:
        active_process = process
        active_kind = kind
        active_event = event
        active_output = output
        active_loop = bool(loop)

    def monitor():
        global active_process, active_kind, active_event, active_output, active_loop

        monitor_bt = (
            bool(check_bt)
            if check_bt is not None
            else (kind == "midi" or (kind == "pattern" and output == "bluetooth"))
        )

        bt_failures = 0

        while process.poll() is None:
            with lock:
                if active_process is not process:
                    return

            if monitor_bt:
                try:
                    config = load_config()
                    device = config.get("bluetooth_device")

                    available = (
                        isinstance(device, str)
                        and bool(device.strip())
                        and bluetooth_available(device)
                    )
                except Exception:
                    available = False

                if available:
                    bt_failures = 0
                else:
                    bt_failures += 1
                    # Isteresi: evita falsi positivi durante brevi transizioni BlueALSA.
                    if bt_failures >= 3:
                        # Interrompe solo se questo processo è ancora quello attivo,
                        # evitando di fermare una riproduzione più recente.
                        with lock:
                            still_active = active_process is process
                        if still_active:
                            label = "MIDI" if kind == "midi" else (
                                "pattern Bluetooth" if kind == "pattern" else f"evento {event} (MIDI)"
                            )
                            logging.warning(
                                "Speaker Bluetooth disconnesso: "
                                "interruzione della riproduzione %s.",
                                label,
                            )
                            stop_active(expected=process)
                        return

            time.sleep(1)

        with lock:
            if active_process is not process:
                return
            active_process = None
            active_kind = None
            active_event = None
            active_output = None
            active_loop = False

        return_code = process.wait()

        logging.info(
            "Riproduzione %s terminata (codice %s).",
            kind,
            return_code,
        )

    threading.Thread(target=monitor, daemon=True).start()


def _resolve_safe_midi(relative):
    if not isinstance(relative, str) or not relative.strip() or "\\" in relative:
        raise ValueError("Percorso MIDI non valido.")
    requested = Path(relative)
    if requested.is_absolute() or ".." in requested.parts:
        raise ValueError("Percorso MIDI non consentito.")
    midi_root_raw = BASE_DIR / "media" / "midi"
    current = midi_root_raw
    for part in requested.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("I collegamenti simbolici non sono consentiti.")
    midi_root = midi_root_raw.resolve(strict=True)
    target = (midi_root / requested).resolve(strict=True)
    if not target.is_relative_to(midi_root) or not target.is_file():
        raise ValueError("File MIDI non valido.")
    if target.suffix.lower() not in (".mid", ".midi"):
        raise ValueError("Sono ammessi soltanto file .mid e .midi.")
    return target


def _resolve_safe_pattern(filename):
    if not isinstance(filename, str) or not filename.strip() or "\\" in filename:
        raise ValueError("Nome file pattern non valido.")
    requested = Path(filename)
    if requested.is_absolute() or len(requested.parts) != 1 or requested.name in (".", ".."):
        raise ValueError("Indicare un nome file relativo alla cartella patterns.")
    patterns_root_raw = BASE_DIR / "media" / "patterns"
    if (patterns_root_raw / requested.name).is_symlink():
        raise ValueError("I collegamenti simbolici non sono consentiti.")
    patterns_root = patterns_root_raw.resolve(strict=True)
    target = (patterns_root / requested.name).resolve(strict=True)
    if target.parent != patterns_root or not target.is_file():
        raise ValueError("File pattern non valido.")
    if target.suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")
    parse_pattern_file(target)
    return target


def _get_sound_spec(config, event, hour=None):
    sounds = config.get("sounds")
    if not isinstance(sounds, dict):
        return {"type": "default"}

    defaults = sounds.get("defaults")
    if not isinstance(defaults, dict):
        defaults = {}

    if event == "hourly":
        overrides = sounds.get("hourly_overrides")
        if isinstance(overrides, dict):
            target_hour = hour if isinstance(hour, int) and 0 <= hour <= 23 else datetime.now().hour
            override = overrides.get(str(target_hour))
            if isinstance(override, dict) and override.get("type"):
                return override

    spec = defaults.get(event)
    if isinstance(spec, dict) and spec.get("type"):
        return spec
    return {"type": "default"}


def _build_event_command(config, event, spec, allow_fallback=True):
    """Restituisce (command, output_label, check_bt, silent)."""
    sound_type = str(spec.get("type", "default")).lower()

    if sound_type == "silent":
        return None, None, False, True

    if sound_type == "pattern":
        rel_path = spec.get("path", "")
        try:
            target = _resolve_safe_pattern(rel_path)
            return (
                [PYTHON, str(BASE_DIR / "pattern_player.py"), "auto", str(target), "--once"],
                "auto",
                False,
                False,
            )
        except (OSError, ValueError, PatternParseError) as error:
            if not allow_fallback:
                raise ValueError(f"Pattern non disponibile: {error}") from error
            logging.warning(
                "Pattern personalizzato per %s non valido/mancante (%s): uso il suono base.",
                event,
                error,
            )
            return [PYTHON, str(BASE_DIR / "audio.py"), event], "auto", False, False

    if sound_type == "midi":
        rel_path = spec.get("path", "")
        try:
            target = _resolve_safe_midi(rel_path)
        except (OSError, ValueError) as error:
            if not allow_fallback:
                raise ValueError(f"MIDI non disponibile: {error}") from error
            logging.warning(
                "MIDI personalizzato per %s non valido/mancante (%s): uso il suono base.",
                event,
                error,
            )
            return [PYTHON, str(BASE_DIR / "audio.py"), event], "auto", False, False

        bt_ready = bluetooth_enabled_for_config(config)
        if bt_ready:
            return [PYTHON, str(BASE_DIR / "midi_player.py"), str(target)], "bluetooth", True, False

        if not allow_fallback:
            raise ValueError("Speaker Bluetooth non disponibile per la prova MIDI.")
        logging.warning(
            "Speaker Bluetooth non disponibile o modalità solo buzzer per MIDI dell'evento %s: fallback al suono base sul buzzer.",
            event,
        )
        return [PYTHON, str(BASE_DIR / "audio.py"), event], "auto", False, False

    return [PYTHON, str(BASE_DIR / "audio.py"), event], "auto", False, False


def play_event(event, hour=None):
    if event not in ("hourly", "down", "pending"):
        raise ValueError("Evento audio non valido.")

    with lock:
        if event == "hourly" and (active_alerts or active_kind in ("alert", "alarm_ring")):
            return {"ok": True, "message": "Rintocco ignorato: allarme o sveglia attiva."}

        if event == "pending" and active_kind == "alert":
            return {"ok": True, "message": "Allarme PENDING ignorato: altro allarme già in riproduzione."}

        if event == "down" and active_kind == "alert" and active_event == "down":
            return {"ok": True, "message": "Allarme DOWN già in riproduzione."}

    config = load_config()

    if not config.get("enabled", False):
        return {"ok": True, "message": "Sistema audio disabilitato."}

    if event == "hourly" and not config.get("hourly_chime", False):
        return {"ok": True, "message": "Rintocco disabilitato."}

    if event == "down" and not config.get("uptime_kuma_down", False):
        return {"ok": True, "message": "Allarme DOWN disabilitato."}

    if event == "pending" and not config.get("uptime_kuma_pending", False):
        return {"ok": True, "message": "Allarme PENDING disabilitato."}

    spec = _get_sound_spec(config, event, hour=hour)
    command, output_label, check_bt, silent = _build_event_command(
        config,
        event,
        spec,
        allow_fallback=True,
    )

    if silent:
        return {"ok": True, "message": "Suono impostato su silenzioso."}

    start_process(
        command,
        "alert" if event in ("down", "pending") else "hourly",
        event,
        output=output_label,
        check_bt=check_bt,
    )

    return {"ok": True, "message": "Riproduzione avviata."}


def play_alarm_sound(kind, spec=None):
    """Avvia la riproduzione sonora di una sveglia ('alarm') o di un timer ('timer').

    Priorità: inferiore solo agli allarmi Uptime Kuma attivi; interrompe suoneria
    oraria, MIDI e pattern manuali. In caso di MIDI con Bluetooth non disponibile,
    esegue fallback automatico sul suono base alarm/timer del buzzer GPIO18.
    """
    if kind not in ("alarm", "timer"):
        raise ValueError("Tipo sveglia/timer non valido.")

    with lock:
        if active_alerts or active_kind == "alert":
            return {"ok": False, "deferred": True, "message": "Allarme Uptime Kuma attivo."}
        if active_kind == "alarm_ring" and active_process is not None and active_process.poll() is None:
            return {"ok": True, "message": "Sveglia/timer già in riproduzione."}

    config = load_config()
    if not config.get("enabled", False):
        return {"ok": False, "error": "Sistema audio disabilitato."}

    clean_spec = spec if isinstance(spec, dict) and spec.get("type") else {"type": "default"}
    if str(clean_spec.get("type", "default")).lower() == "silent":
        clean_spec = {"type": "default"}

    command, output_label, check_bt, _ = _build_event_command(
        config,
        kind,
        clean_spec,
        allow_fallback=True,
    )

    start_process(
        command,
        "alarm_ring",
        kind,
        output=output_label,
        check_bt=check_bt,
    )
    return {"ok": True, "message": f"Riproduzione {kind} avviata."}


def stop_alarm_sound():
    """Interrompe la riproduzione di una sveglia o timer senza toccare gli allarmi Kuma."""
    with lock:
        is_alarm = active_kind == "alarm_ring"
    if is_alarm:
        stop_active()
    return {"ok": True, "message": "Suoneria sveglia/timer fermata."}


def preview_sound(spec, event="hourly"):
    if event not in ("hourly", "down", "pending", "alarm", "timer"):
        event = "hourly"
    if not isinstance(spec, dict):
        raise ValueError("Configurazione suono non valida.")

    config = load_config()
    if not config.get("enabled", False):
        return {"ok": False, "error": "Sistema audio disabilitato."}

    with lock:
        if active_alerts or active_kind in ("alert", "alarm_ring"):
            return {
                "ok": False,
                "error": "Prova suono bloccata: allarme o sveglia attiva.",
            }

    command, output_label, check_bt, silent = _build_event_command(
        config,
        event,
        spec,
        allow_fallback=True,
    )
    if silent:
        return {"ok": True, "message": "Suono silenzioso: nessuna riproduzione."}

    sound_type = str(spec.get("type", "default")).lower()
    kind = "midi" if check_bt else ("pattern" if sound_type == "pattern" else "hourly")
    start_process(
        command,
        kind,
        spec.get("path") or event,
        output=output_label,
        check_bt=check_bt,
    )
    return {"ok": True, "message": "Prova suono avviata."}


def set_alerts(statuses):
    global active_alerts

    if not isinstance(statuses, list):
        raise ValueError("Elenco degli allarmi non valido.")

    alerts = {
        str(status).lower()
        for status in statuses
        if str(status).lower() in ("down", "pending")
    }

    with lock:
        previous_alerts = active_alerts.copy()
        was_alerting = bool(active_alerts)
        active_alerts = alerts
        stop_for_new_alert = bool(alerts) and active_kind in ("midi", "hourly", "pattern", "alarm_ring")
        stop_for_cleared_alert = (
            active_kind == "alert"
            and (
                (active_event == "down" and "down" not in alerts)
                or (active_event == "pending" and not alerts)
            )
        )
        should_stop = stop_for_new_alert or stop_for_cleared_alert

    if should_stop:
        stop_active()

    if alerts != previous_alerts:
        if alerts:
            logging.warning("Allarmi attivi: %s", ", ".join(sorted(alerts)))
        elif was_alerting:
            logging.info("Nessun allarme Uptime Kuma attivo.")

    return {"ok": True, "alerts": sorted(alerts)}



def play_midi(filename):
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("Percorso MIDI non valido.")

    midi_root = (BASE_DIR / "media" / "midi").resolve(strict=True)
    requested = Path(filename)

    if requested.is_absolute():
        raise ValueError("Indicare un percorso MIDI relativo alla raccolta.")

    target = (midi_root / requested).resolve()

    if not target.is_relative_to(midi_root):
        raise ValueError("Il file deve trovarsi nella raccolta MIDI.")

    if target.suffix.lower() not in (".mid", ".midi"):
        raise ValueError("Sono ammessi soltanto file .mid e .midi.")

    if not target.is_file():
        raise FileNotFoundError(f"File MIDI non trovato: {filename}")

    config = load_config()

    if not config.get("enabled", False):
        return {"ok": False, "error": "Sistema audio disabilitato."}

    with lock:
        if active_alerts or active_kind == "alarm_ring":
            return {
                "ok": False,
                "error": "Riproduzione MIDI bloccata: allarme o sveglia attiva.",
            }
    device = config.get("bluetooth_device")

    if not isinstance(device, str) or not device.strip() or not bluetooth_available(device):
        return {
            "ok": False,
            "error": "Speaker Bluetooth non disponibile. Accendi lo speaker e attendi la connessione per riprodurre i file MIDI.",
        }

    start_process(
        [PYTHON, str(BASE_DIR / "midi_player.py"), str(target)],
        "midi",
        target.name,
    )

    return {"ok": True, "message": "Riproduzione MIDI avviata."}


def play_pattern(filename, output, loop=False):
    if not isinstance(filename, str) or not filename.strip():
        raise ValueError("Nome file pattern non valido.")

    if not isinstance(output, str):
        raise ValueError("Uscita audio non valida: usare 'buzzer' oppure 'bluetooth'.")

    if not isinstance(loop, bool):
        raise ValueError("Parametro 'loop' non valido (atteso booleano).")

    output_mode = output.strip().lower()
    if output_mode not in ("buzzer", "bluetooth"):
        raise ValueError("Uscita audio non valida: usare 'buzzer' oppure 'bluetooth'.")

    patterns_root = (BASE_DIR / "media" / "patterns").resolve(strict=True)
    requested = Path(filename)

    if requested.is_absolute():
        raise ValueError("Indicare un nome file relativo alla cartella patterns.")

    target = (patterns_root / requested).resolve()

    if target.parent != patterns_root:
        raise ValueError("Il file deve trovarsi direttamente nella cartella patterns.")

    if target.suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")

    if not target.is_file():
        raise FileNotFoundError(f"File pattern non trovato: {filename}")

    parsed = parse_pattern_file(target)
    config = load_config()

    if not config.get("enabled", False):
        return {"ok": False, "error": "Sistema audio disabilitato."}

    with lock:
        if active_alerts or active_kind in ("alert", "alarm_ring"):
            return {
                "ok": False,
                "error": "Riproduzione pattern bloccata: allarme o sveglia attiva.",
            }

        if active_kind == "hourly":
            return {
                "ok": False,
                "error": "Riproduzione pattern bloccata: suoneria oraria in corso.",
            }

    if output_mode == "bluetooth":
        device = config.get("bluetooth_device")
        if not isinstance(device, str) or not device.strip() or not bluetooth_available(device):
            return {
                "ok": False,
                "error": "Speaker Bluetooth non disponibile. Accendi lo speaker e attendi la connessione per riprodurre il pattern via Bluetooth.",
            }

    command = [PYTHON, str(BASE_DIR / "pattern_player.py"), output_mode, str(target)]
    if loop:
        command.append("--loop")

    start_process(
        command,
        "pattern",
        target.name,
        output=output_mode,
        loop=loop,
    )

    loop_label = " · loop" if loop else ""
    return {
        "ok": True,
        "message": f"Riproduzione pattern avviata ({output_mode}{loop_label}).",
        "name": parsed.name,
        "output": output_mode,
        "loop": loop,
    }


def handle_command(message):
    command = message.get("command")

    if command == "status":
        with lock:
            return {
                "ok": True,
                "playing": active_kind,
                "event": active_event,
                "output": active_output,
                "loop": active_loop,
                "alerts": sorted(active_alerts),
            }

    if command not in ("set_alerts", "play_event", "play_alarm_sound", "stop_alarm_sound", "play_midi", "play_pattern", "preview_sound", "stop"):
        raise ValueError("Comando sconosciuto.")

    with command_lock:
        if command == "set_alerts":
            return set_alerts(message.get("statuses"))

        if command == "play_event":
            return play_event(message.get("event"), hour=message.get("hour"))

        if command == "play_alarm_sound":
            return play_alarm_sound(message.get("kind", "alarm"), spec=message.get("spec"))

        if command == "stop_alarm_sound":
            return stop_alarm_sound()

        if command == "play_midi":
            return play_midi(message.get("filename"))

        if command == "play_pattern":
            loop_flag = message.get("loop", False)
            return play_pattern(message.get("filename"), message.get("output"), loop=loop_flag)

        if command == "preview_sound":
            return preview_sound(message.get("spec"), event=message.get("event", "hourly"))

        if command == "stop":
            with lock:
                kind = active_kind

            if kind in ("midi", "hourly", "pattern"):
                stop_active()

            return {"ok": True, "message": "Richiesta di arresto elaborata."}

    raise ValueError("Comando sconosciuto.")


class RequestHandler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            line = self.rfile.readline(65537)

            if not line or len(line) > 65536:
                raise ValueError("Richiesta vuota o troppo grande.")

            message = json.loads(line.decode("utf-8"))
            result = handle_command(message)

        except Exception as error:
            logging.warning("Richiesta audio non valida: %s", error)
            result = {"ok": False, "error": str(error)}

        self.wfile.write(
            (json.dumps(result) + "\n").encode("utf-8")
        )


class AudioServer(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    Path(SOCKET_PATH).parent.mkdir(parents=True, exist_ok=True)

    try:
        os.unlink(SOCKET_PATH)
    except FileNotFoundError:
        pass

    with AudioServer(SOCKET_PATH, RequestHandler) as server:
        os.chmod(SOCKET_PATH, 0o660)
        logging.info("Gestore audio avviato: %s", SOCKET_PATH)

        try:
            server.serve_forever()
        finally:
            stop_active()


if __name__ == "__main__":
    main()
