#!/usr/bin/env python3
"""Motore audio WallClock con selezione automatica Bluetooth/PWM."""

import io
import json
import logging
import math
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
import wave

from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(BASE_DIR.parent))

from audio.patterns import PATTERNS, BUZZER_PATTERNS

CONFIG_FILE = BASE_DIR / "config.json"

PWM_DIR = Path("/sys/class/pwm/pwmchip0/pwm0")
PWM_PERIOD = PWM_DIR / "period"
PWM_DUTY = PWM_DIR / "duty_cycle"
PWM_ENABLE = PWM_DIR / "enable"

PLAY_LOCK = threading.Lock()
STOP_EVENT = threading.Event()


def request_stop(signum, frame):
    STOP_EVENT.set()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def load_config():
    with CONFIG_FILE.open(encoding="utf-8") as file:
        return json.load(file)


def create_wav(sequence, volume, sample_rate=44100, channels=1):
    buffer = io.BytesIO()
    silence = 0.06
    gain = min(1.0, volume * 2.2)
    fade_samples = max(1, round(sample_rate * 0.0068))
    ch = 2 if channels == 2 else 1

    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(ch)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)

        for frequency, duration in sequence:
            count = int(sample_rate * duration)
            samples = bytearray()

            for i in range(count):
                envelope = min(1.0, i / fade_samples, (count - i) / fade_samples)
                value = int(
                    32767 * gain * envelope *
                    math.sin(2 * math.pi * frequency * i / sample_rate)
                )
                frame = value.to_bytes(2, byteorder="little", signed=True)
                samples.extend(frame * ch)

            wav.writeframes(samples)

            pause = int(sample_rate * silence)
            wav.writeframes(b"\x00\x00" * (pause * ch))

    return buffer.getvalue()


def bluetooth_pcm_path(device):
    """Restituisce il percorso PCM BlueALSA A2DP per il dispositivo, se presente."""
    try:
        pcm_list = subprocess.run(
            ["/usr/bin/bluealsa-cli", "list-pcms"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if pcm_list.returncode != 0:
            return None

        pcm_device = "dev_" + device.replace(":", "_")
        for line in pcm_list.stdout.splitlines():
            candidate = line.strip()
            if pcm_device in candidate and "a2dpsrc/sink" in candidate:
                return candidate
    except (OSError, subprocess.TimeoutExpired):
        logging.exception("Lettura elenco PCM BlueALSA non riuscita.")

    return None


def bluetooth_pcm_format(device, default_rate=44100, default_channels=2):
    """Legge (sample_rate, channels) negoziati con lo speaker BlueALSA."""
    pcm_path = bluetooth_pcm_path(device)
    if not pcm_path:
        return default_rate, default_channels

    rate = default_rate
    channels = default_channels
    try:
        info = subprocess.run(
            ["/usr/bin/bluealsa-cli", "info", pcm_path],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if info.returncode == 0:
            rate_match = re.search(r"Sampling:\s*(\d+)\s*Hz", info.stdout)
            if rate_match:
                parsed_rate = int(rate_match.group(1))
                if 8000 <= parsed_rate <= 192000:
                    rate = parsed_rate
            ch_match = re.search(r"Channels:\s*(\d+)", info.stdout)
            if ch_match:
                parsed_ch = int(ch_match.group(1))
                if parsed_ch in (1, 2):
                    channels = parsed_ch
    except (OSError, subprocess.TimeoutExpired):
        logging.exception("Lettura info PCM BlueALSA non riuscita.")

    return rate, channels


def bluetooth_sample_rate(device, default=44100):
    """Legge la frequenza di campionamento negoziata con lo speaker BlueALSA."""
    rate, _ = bluetooth_pcm_format(device, default_rate=default, default_channels=2)
    return rate


def bluetooth_available(device):
    if not isinstance(device, str) or not device.strip():
        return False
    try:
        info = subprocess.run(
            ["/usr/bin/bluetoothctl", "info", device],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )

        if "Connected: yes" not in info.stdout:
            return False

        pcm_list = subprocess.run(
            ["/usr/bin/bluealsa-cli", "list-pcms"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )

        pcm_device = "dev_" + device.replace(":", "_")

        return (
            pcm_list.returncode == 0
            and pcm_device in pcm_list.stdout
            and "a2dpsrc/sink" in pcm_list.stdout
        )

    except (OSError, subprocess.TimeoutExpired):
        logging.exception("Verifica Bluetooth non riuscita.")
        return False


def bluetooth_enabled_for_config(config):
    """Restituisce True solo se l'uscita Bluetooth è abilitata e lo speaker è pronto."""
    if not isinstance(config, dict):
        return False
    if str(config.get("output", "bluetooth")).strip().lower() == "buzzer":
        return False
    device = config.get("bluetooth_device")
    return isinstance(device, str) and bool(device.strip()) and bluetooth_available(device)


def play_bluetooth(event, device, volume, state_directory):
    sample_rate, channels = bluetooth_pcm_format(device, default_rate=48000, default_channels=2)
    audio_data = create_wav(PATTERNS[event], volume, sample_rate=sample_rate, channels=channels)

    os.makedirs(state_directory, exist_ok=True)

    fd, filename = tempfile.mkstemp(
        suffix=".wav",
        dir=state_directory,
    )

    try:
        with os.fdopen(fd, "wb") as file:
            file.write(audio_data)

        process = subprocess.Popen(
            [
                "/usr/bin/aplay",
                "-q",
                "-D",
                f"bluealsa:DEV={device},PROFILE=a2dp",
                filename,
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + 15

        while process.poll() is None:
            if STOP_EVENT.wait(0.05):
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                return

            if time.monotonic() >= deadline:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                raise subprocess.TimeoutExpired(process.args, 15)

        if process.returncode != 0:
            raise subprocess.CalledProcessError(process.returncode, process.args)

    finally:
        if os.path.exists(filename):
            os.unlink(filename)


def disable_pwm():
    try:
        PWM_ENABLE.write_text("0", encoding="ascii")
    except OSError:
        logging.exception("Impossibile disabilitare il PWM.")


def play_buzzer(event):
    if not PWM_DIR.is_dir():
        raise RuntimeError("Canale PWM GPIO18 non disponibile.")

    try:
        for frequency, duration in BUZZER_PATTERNS[event]:
            if STOP_EVENT.is_set():
                break

            if frequency == 0:
                disable_pwm()
                if STOP_EVENT.wait(duration):
                    break
                continue

            period = 1_000_000_000 // frequency
            duty = period // 2

            # Il periodo viene modificato solo a PWM disabilitato.
            disable_pwm()
            PWM_PERIOD.write_text(str(period), encoding="ascii")
            PWM_DUTY.write_text(str(duty), encoding="ascii")
            PWM_ENABLE.write_text("1", encoding="ascii")

            if STOP_EVENT.wait(duration):
                break

    finally:
        disable_pwm()


def play(event):
    if event not in PATTERNS or event not in BUZZER_PATTERNS:
        raise ValueError(f"Evento audio sconosciuto: {event}")

    with PLAY_LOCK:
        config = load_config()

        if not config.get("enabled", False):
            return

        if event == "hourly" and not config.get("hourly_chime", False):
            return
        if event == "down" and not config.get("uptime_kuma_down", False):
            return
        if event == "pending" and not config.get("uptime_kuma_pending", False):
            return

        device = config.get("bluetooth_device", "")
        volume = max(0.0, min(1.0, float(config.get("volume", 0.35))))
        state_directory = config.get("state_directory", "/tmp/wallclock/audio")

        if bluetooth_enabled_for_config(config):
            try:
                logging.info("Riproduzione Bluetooth: %s", event)
                play_bluetooth(event, device, volume, state_directory)
                return
            except (OSError, subprocess.SubprocessError) as error:
                if STOP_EVENT.is_set():
                    return
                logging.warning(
                    "Riproduzione Bluetooth fallita (%s): uso il buzzer.",
                    error,
                )

        else:
            logging.info("Uscita su buzzer PWM (modalità solo buzzer o Bluetooth non disponibile).")

        if STOP_EVENT.is_set():
            return

        logging.info("Riproduzione buzzer: %s", event)
        play_buzzer(event)


if __name__ == "__main__":
    import sys

    # Registra i gestori solo in esecuzione diretta per non sovrascrivere
    # quelli dei moduli che importano audio.py (es. midi_player.py).
    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    if len(sys.argv) != 2:
        raise SystemExit("Uso: audio.py hourly|down|pending|alarm|timer")

    play(sys.argv[1])
