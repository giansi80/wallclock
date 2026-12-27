#!/usr/bin/env python3
"""Riproduzione MIDI WallClock: Bluetooth oppure buzzer PWM GPIO18."""

import json
import logging
import math
import signal
import subprocess
import sys
import threading
import time

from pathlib import Path

import os

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import mido

from audio.audio import bluetooth_available, bluetooth_sample_rate, disable_pwm

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.json"
SOUNDFONT = Path("/usr/share/sounds/sf2/FluidR3_GM.sf2")
PWM_DIR = Path("/sys/class/pwm/pwmchip0/pwm0")
PWM_PERIOD = PWM_DIR / "period"
PWM_DUTY = PWM_DIR / "duty_cycle"
PWM_ENABLE = PWM_DIR / "enable"

BUZZER_TRACK = 9  # Traccia 10, indice Python 9.
STOP_EVENT = threading.Event()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def request_stop(signum, frame):
    STOP_EVENT.set()


signal.signal(signal.SIGTERM, request_stop)
signal.signal(signal.SIGINT, request_stop)


def load_config():
    with CONFIG_FILE.open(encoding="utf-8") as file:
        return json.load(file)


def midi_tempo_events(midi):
    """Costruisce la mappa globale dei cambi di tempo in tick assoluti."""
    events = []

    for track in midi.tracks:
        absolute_ticks = 0

        for message in track:
            absolute_ticks += message.time

            if message.type == "set_tempo":
                events.append((absolute_ticks, message.tempo))

    events.sort(key=lambda item: item[0])

    tempo_map = [(0, 500000)]
    for tick, tempo in events:
        if tempo_map[-1][0] == tick:
            tempo_map[-1] = (tick, tempo)
        else:
            tempo_map.append((tick, tempo))

    return tempo_map


def ticks_to_seconds(target, tempo_map, ticks_per_beat):
    seconds = 0.0
    previous_tick = 0
    tempo = 500000

    for tick, next_tempo in tempo_map:
        if tick >= target:
            break

        seconds += (
            (tick - previous_tick) * tempo
            / ticks_per_beat / 1_000_000
        )
        previous_tick = tick
        tempo = next_tempo

    seconds += (
        (target - previous_tick) * tempo
        / ticks_per_beat / 1_000_000
    )

    return seconds


def buzzer_events(midi):
    """Estrae gli eventi della traccia melodica con tempi assoluti."""
    if len(midi.tracks) <= BUZZER_TRACK:
        raise ValueError("Il MIDI non contiene la traccia melodica prevista.")

    tempo_map = midi_tempo_events(midi)
    track = midi.tracks[BUZZER_TRACK]
    absolute_ticks = 0
    events = []

    for message in track:
        absolute_ticks += message.time

        if message.type not in ("note_on", "note_off"):
            continue

        if message.type == "note_on" and message.velocity > 0:
            action = "on"
        else:
            action = "off"

        events.append((
            ticks_to_seconds(
                absolute_ticks,
                tempo_map,
                midi.ticks_per_beat,
            ),
            action,
            message.note,
        ))

    return events


def wait_until(target):
    while not STOP_EVENT.is_set():
        remaining = target - time.monotonic()

        if remaining <= 0:
            return True

        STOP_EVENT.wait(min(remaining, 0.02))

    return False


def set_buzzer_frequency(note):
    frequency = round(440 * (2 ** ((note - 69) / 12)))

    if frequency <= 0:
        disable_pwm()
        return

    period = 1_000_000_000 // frequency
    duty = period // 2

    disable_pwm()
    PWM_PERIOD.write_text(str(period), encoding="ascii")
    PWM_DUTY.write_text(str(duty), encoding="ascii")
    PWM_ENABLE.write_text("1", encoding="ascii")


def play_buzzer(midi):
    if not PWM_DIR.is_dir():
        raise RuntimeError("Canale PWM GPIO18 non disponibile.")

    events = buzzer_events(midi)
    start = time.monotonic()

    logging.info("Riproduzione MIDI sul buzzer: traccia %s.", BUZZER_TRACK + 1)

    try:
        for event_time, action, note in events:
            if not wait_until(start + event_time):
                break

            if action == "on":
                set_buzzer_frequency(note)
            else:
                disable_pwm()

    finally:
        disable_pwm()
        logging.info("PWM buzzer disabilitato.")


def play_bluetooth(filename, device, gain):
    sample_rate = bluetooth_sample_rate(device)
    command = [
        "/usr/bin/fluidsynth",
        "-ni",
        "-a", "alsa",
        "-o", f"audio.alsa.device=bluealsa:DEV={device},PROFILE=a2dp",
        "-o", f"synth.sample-rate={sample_rate}",
        "-g", str(gain),
        str(SOUNDFONT),
        str(filename),
    ]

    logging.info("Riproduzione MIDI Bluetooth (%s Hz): %s", sample_rate, filename.name)

    process = subprocess.Popen(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    while process.poll() is None:
        if STOP_EVENT.wait(0.1):
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            return False

    if process.returncode != 0:
        raise RuntimeError(
            f"FluidSynth terminato con codice {process.returncode}."
        )

    return True


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Uso: midi_player.py file.mid")

    filename = Path(sys.argv[1]).resolve()
    midi_root = (BASE_DIR / "media" / "midi").resolve()

    if filename.suffix.lower() not in (".mid", ".midi"):
        raise ValueError("Sono ammessi soltanto file .mid e .midi.")

    if not filename.is_relative_to(midi_root):
        raise ValueError("Il file MIDI deve trovarsi nella cartella MIDI.")

    if not filename.is_file():
        raise FileNotFoundError(filename)

    midi = mido.MidiFile(filename, clip=True)
    config = load_config()

    if not config.get("enabled", False):
        raise RuntimeError("Sistema audio disabilitato.")

    if STOP_EVENT.is_set():
        return

    device = config["bluetooth_device"]
    gain = max(0.0, min(10.0, float(config.get("midi_gain", 0.8))))

    if not bluetooth_available(device):
        raise RuntimeError(
            "Speaker Bluetooth non disponibile o non connesso."
        )

    if STOP_EVENT.is_set():
        return

    try:
        play_bluetooth(filename, device, gain)
    except (OSError, RuntimeError) as error:
        if STOP_EVENT.is_set():
            return
        raise RuntimeError(
            f"Riproduzione MIDI Bluetooth non riuscita: {error}"
        ) from error

if __name__ == "__main__":
    try:
        main()
    except Exception:
        logging.exception("Errore durante la riproduzione MIDI.")
        disable_pwm()
        raise
