#!/usr/bin/env python3
"""Motore di riproduzione per pattern personalizzati (.txt): buzzer PWM o Bluetooth."""

import io
import logging
import math
import os
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(BASE_DIR.parent))

from audio.audio import (
    PWM_DIR,
    PWM_DUTY,
    PWM_ENABLE,
    PWM_PERIOD,
    bluetooth_available,
    bluetooth_enabled_for_config,
    bluetooth_pcm_format,
    disable_pwm,
    load_config,
)
from audio.pattern_parser import parse_pattern_file

PATTERNS_ROOT = BASE_DIR / "media" / "patterns"
SAMPLE_RATE = 44_100
FADE_SECONDS = 0.003  # 3 ms di fade-in/out per evitare click sullo speaker BT
SWEEP_STEP_MS = 15  # Passo aggiornamento PWM per SWEEP sul buzzer
CHORD_ARP_MS = 30  # Passo arpeggio rapido chiptune per accordi sul buzzer
MAX_LOOP_SECONDS = 600.0  # Limite massimo di sicurezza (10 minuti) per loop continuo
STOP_EVENT = threading.Event()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)


def request_stop(signum, frame):
    STOP_EVENT.set()


def _envelope(index, count, fade_len):
    if fade_len <= 0:
        return 1.0
    if index < fade_len:
        return index / fade_len
    if index >= count - fade_len:
        return (count - 1 - index) / fade_len
    return 1.0


def _pack_samples(samples, channels):
    if channels == 2:
        stereo = []
        for s in samples:
            stereo.append(s)
            stereo.append(s)
        return struct.pack(f"<{len(stereo)}h", *stereo)
    return struct.pack(f"<{len(samples)}h", *samples)


def create_pattern_wav(parsed_pattern, volume, sample_rate=SAMPLE_RATE, channels=1):
    """Genera un WAV PCM 16-bit per un singolo passaggio del pattern."""
    buffer = io.BytesIO()
    gain = max(0.0, min(1.0, volume * 2.2))
    amplitude = 32767.0 * gain
    fade_target = int(sample_rate * FADE_SECONDS)
    two_pi_over_sr = 2.0 * math.pi / sample_rate
    sin_fn = math.sin
    ch = 2 if channels == 2 else 1

    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(ch)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)

        for step in parsed_pattern.steps:
            if STOP_EVENT.is_set():
                return None

            count = max(1, round(sample_rate * step.duration_ms / 1000.0))

            if step.kind == "rest":
                wav.writeframes(b"\x00\x00" * (count * ch))
                continue

            fade_len = min(count // 2, fade_target)

            if step.kind == "sweep":
                start_freq, end_freq = step.frequencies
                phase = 0.0
                denom = max(1, count - 1)
                samples = []
                for i in range(count):
                    freq = start_freq + (end_freq - start_freq) * (i / denom)
                    phase += two_pi_over_sr * freq
                    samples.append(
                        int(amplitude * _envelope(i, count, fade_len) * sin_fn(phase))
                    )
                wav.writeframes(_pack_samples(samples, ch))
                continue

            if step.kind == "chord":
                freqs = step.frequencies
                norm = amplitude / len(freqs)
                omegas = [two_pi_over_sr * f for f in freqs]
                samples = [
                    int(
                        norm
                        * _envelope(i, count, fade_len)
                        * sum(sin_fn(omega * i) for omega in omegas)
                    )
                    for i in range(count)
                ]
                wav.writeframes(_pack_samples(samples, ch))
                continue

            # Tono singolo
            omega = two_pi_over_sr * step.frequency
            samples = [
                int(amplitude * _envelope(i, count, fade_len) * sin_fn(omega * i))
                for i in range(count)
            ]
            wav.writeframes(_pack_samples(samples, ch))

    return buffer.getvalue()


def _terminate_process(process):
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()


def _remaining_loop_budget(loop_deadline):
    if loop_deadline is None:
        return None
    return loop_deadline - time.monotonic()


def play_bluetooth(parsed_pattern, device, volume, state_directory, loop=False, once=False):
    """Riproduce il pattern su Bluetooth riutilizzando un unico file .wav per i loop."""
    sample_rate, channels = bluetooth_pcm_format(device, default_rate=48000, default_channels=2)
    audio_data = create_pattern_wav(parsed_pattern, volume, sample_rate=sample_rate, channels=channels)
    if audio_data is None or STOP_EVENT.is_set():
        return

    os.makedirs(state_directory, exist_ok=True)
    fd, filename = tempfile.mkstemp(suffix=".wav", dir=state_directory)

    repeat_count = None if loop else (1 if once else max(1, parsed_pattern.repeat))
    loop_deadline = time.monotonic() + MAX_LOOP_SECONDS if (loop or repeat_count > 1) else None
    single_timeout = max(15.0, parsed_pattern.total_duration_ms / 1000.0 + 10.0)

    try:
        with os.fdopen(fd, "wb") as wav_file:
            wav_file.write(audio_data)

        iteration = 0
        while not STOP_EVENT.is_set():
            if repeat_count is not None and iteration >= repeat_count:
                break

            budget = _remaining_loop_budget(loop_deadline)
            if budget is not None and budget <= 0:
                logging.warning("Raggiunto limite massimo di ripetizione (%ss).", int(MAX_LOOP_SECONDS))
                break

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

            deadline = time.monotonic() + single_timeout

            while process.poll() is None:
                if STOP_EVENT.wait(0.05):
                    _terminate_process(process)
                    return

                budget = _remaining_loop_budget(loop_deadline)
                if budget is not None and budget <= 0:
                    _terminate_process(process)
                    logging.warning("Raggiunto limite massimo di ripetizione (%ss).", int(MAX_LOOP_SECONDS))
                    return

                if time.monotonic() >= deadline:
                    _terminate_process(process)
                    raise subprocess.TimeoutExpired(process.args, single_timeout)

            if process.returncode != 0:
                raise subprocess.CalledProcessError(process.returncode, process.args)

            iteration += 1

    finally:
        if os.path.exists(filename):
            os.unlink(filename)


def _set_pwm_frequency(frequency):
    period = round(1_000_000_000 / frequency)
    duty = period // 2
    # Il periodo PWM va aggiornato solo a canale disabilitato.
    disable_pwm()
    PWM_PERIOD.write_text(str(period), encoding="ascii")
    PWM_DUTY.write_text(str(duty), encoding="ascii")
    PWM_ENABLE.write_text("1", encoding="ascii")


def _play_buzzer_step(step, loop_deadline):
    """Esegue un singolo step sul buzzer (tono, pausa, sweep o accordo arpeggiato)."""
    if step.kind == "rest":
        disable_pwm()
        duration = step.duration_ms / 1000.0
        if loop_deadline is not None:
            remaining_budget = loop_deadline - time.monotonic()
            if remaining_budget <= 0:
                return False
            duration = min(duration, remaining_budget)
        return not STOP_EVENT.wait(duration)

    if step.kind == "sweep":
        start_freq, end_freq = step.frequencies
        total_ms = step.duration_ms
        steps_count = max(1, math.ceil(total_ms / SWEEP_STEP_MS))
        elapsed_ms = 0
        for index in range(steps_count):
            if STOP_EVENT.is_set():
                return False
            if loop_deadline is not None and time.monotonic() >= loop_deadline:
                return False
            slice_ms = min(SWEEP_STEP_MS, total_ms - elapsed_ms)
            ratio = index / max(1, steps_count - 1)
            freq = start_freq + (end_freq - start_freq) * ratio
            _set_pwm_frequency(freq)
            if STOP_EVENT.wait(slice_ms / 1000.0):
                return False
            elapsed_ms += slice_ms
        return True

    if step.kind == "chord":
        # Buzzer monofonico: arpeggio rapido chiptune tra le note dell'accordo.
        freqs = step.frequencies
        remaining_ms = step.duration_ms
        index = 0
        while remaining_ms > 0:
            if STOP_EVENT.is_set():
                return False
            if loop_deadline is not None and time.monotonic() >= loop_deadline:
                return False
            slice_ms = min(CHORD_ARP_MS, remaining_ms)
            _set_pwm_frequency(freqs[index % len(freqs)])
            if STOP_EVENT.wait(slice_ms / 1000.0):
                return False
            remaining_ms -= slice_ms
            index += 1
        return True

    # Tono singolo
    _set_pwm_frequency(step.frequency)
    duration = step.duration_ms / 1000.0
    if loop_deadline is not None:
        remaining_budget = loop_deadline - time.monotonic()
        if remaining_budget <= 0:
            return False
        duration = min(duration, remaining_budget)
    return not STOP_EVENT.wait(duration)


def play_buzzer(parsed_pattern, loop=False, once=False):
    """Riproduce il pattern sul buzzer passivo MH-FMD tramite PWM GPIO18."""
    if not PWM_DIR.is_dir():
        raise RuntimeError("Canale PWM GPIO18 non disponibile.")

    repeat_count = None if loop else (1 if once else max(1, parsed_pattern.repeat))
    loop_deadline = time.monotonic() + MAX_LOOP_SECONDS if (loop or repeat_count > 1) else None

    try:
        iteration = 0
        while not STOP_EVENT.is_set():
            if repeat_count is not None and iteration >= repeat_count:
                break
            if loop_deadline is not None and time.monotonic() >= loop_deadline:
                logging.warning("Raggiunto limite massimo di ripetizione (%ss).", int(MAX_LOOP_SECONDS))
                break

            for step in parsed_pattern.steps:
                if not _play_buzzer_step(step, loop_deadline):
                    return

            iteration += 1
    finally:
        disable_pwm()


def run(mode, filename_arg, loop=False, once=False):
    if mode not in ("buzzer", "bluetooth", "auto"):
        raise ValueError("Modalità non valida: usare 'buzzer', 'bluetooth' oppure 'auto'.")

    patterns_root = PATTERNS_ROOT.resolve(strict=True)
    target = Path(filename_arg).resolve()

    if target.parent != patterns_root:
        raise ValueError("Il file pattern deve trovarsi nella cartella patterns.")

    if target.suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")

    if not target.is_file():
        raise FileNotFoundError(f"File pattern non trovato: {target.name}")

    parsed = parse_pattern_file(target)
    config = load_config()

    if not config.get("enabled", False):
        raise RuntimeError("Sistema audio disabilitato.")

    if STOP_EVENT.is_set():
        return

    if mode == "buzzer":
        logging.info("Riproduzione pattern su buzzer: %s (loop=%s, once=%s)", target.name, loop, once)
        play_buzzer(parsed, loop=loop, once=once)
        return

    device = config.get("bluetooth_device", "")
    volume = max(0.0, min(1.0, float(config.get("volume", 0.35))))
    state_directory = config.get("state_directory", "/tmp/wallclock/audio")

    if mode == "auto":
        bt_ready = bluetooth_enabled_for_config(config)
        if bt_ready:
            try:
                logging.info("Riproduzione pattern (auto->Bluetooth): %s (once=%s)", target.name, once)
                play_bluetooth(parsed, device, volume, state_directory, loop=loop, once=once)
                return
            except (OSError, subprocess.SubprocessError) as error:
                if STOP_EVENT.is_set():
                    return
                logging.warning(
                    "Riproduzione pattern Bluetooth fallita (%s): uso il buzzer.",
                    error,
                )
        else:
            logging.info("Modalità solo buzzer o Bluetooth non disponibile: uso il buzzer per %s.", target.name)

        if STOP_EVENT.is_set():
            return

        logging.info("Riproduzione pattern (auto->buzzer): %s (once=%s)", target.name, once)
        play_buzzer(parsed, loop=loop, once=once)
        return

    bt_ready = isinstance(device, str) and bool(device.strip()) and bluetooth_available(device)
    if not bt_ready:
        raise RuntimeError(
            "Speaker Bluetooth non disponibile o non connesso."
        )

    logging.info("Riproduzione pattern su Bluetooth: %s (loop=%s, once=%s)", target.name, loop, once)
    play_bluetooth(parsed, device, volume, state_directory, loop=loop, once=once)


def main():
    if len(sys.argv) < 3:
        raise SystemExit("Uso: pattern_player.py buzzer|bluetooth|auto file_pattern.txt [--loop|--once]")

    loop = False
    once = False
    for flag in sys.argv[3:]:
        if flag == "--loop":
            loop = True
        elif flag == "--once":
            once = True
        else:
            raise SystemExit(f"Opzione non valida: {flag}")

    if loop and once:
        raise SystemExit("Le opzioni --loop e --once non possono essere usate insieme.")

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    mode = sys.argv[1].lower()
    filename_arg = sys.argv[2]

    try:
        run(mode, filename_arg, loop=loop, once=once)
    except Exception:
        logging.exception("Errore durante la riproduzione del pattern.")
        if mode in ("buzzer", "auto"):
            disable_pwm()
        raise


if __name__ == "__main__":
    main()
