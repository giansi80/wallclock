#!/usr/bin/env python3
"""API Bluetooth di WallClock: stato, scansione, pairing, connessione e selezione speaker."""

import json
import os
import re
import select
import subprocess
import tempfile
import threading
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CONFIG_FILE = PROJECT_DIR / "audio" / "config.json"

BLUETOOTHCTL = "/usr/bin/bluetoothctl"
BLUEALSA_CLI = "/usr/bin/bluealsa-cli"

MAX_JSON_SIZE = 4096
MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")
DEVICE_LINE_RE = re.compile(r"Device\s+([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\s+(.*)$")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\r")

# UUID A2DP Audio Sink (standard Bluetooth)
AUDIO_SINK_UUID = "0000110b-"
AUDIO_ICONS = {"audio-card", "audio-headphones", "audio-headset", "audio-speakers"}

BT_LOCK = threading.Lock()


def _strip_ansi(text):
    return ANSI_RE.sub("", text or "")


def _validate_mac(mac):
    if not isinstance(mac, str) or not MAC_RE.fullmatch(mac.strip()):
        raise ValueError("Indirizzo MAC Bluetooth non valido.")
    return mac.strip().upper()


def _load_audio_config():
    with CONFIG_FILE.open(encoding="utf-8") as file:
        return json.load(file)


def _save_audio_config(config):
    mode = None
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


def _run_bt(args, timeout=10):
    try:
        result = subprocess.run(
            [BLUETOOTHCTL, *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return result.returncode, _strip_ansi(result.stdout), _strip_ansi(result.stderr)
    except FileNotFoundError as error:
        raise RuntimeError("Comando bluetoothctl non disponibile sul sistema.") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError("Operazione Bluetooth scaduta (timeout).") from error


def _list_bluealsa_a2dp_macs():
    """Restituisce l'insieme dei MAC attualmente pronti come sink A2DP in BlueALSA."""
    ready = set()
    try:
        result = subprocess.run(
            [BLUEALSA_CLI, "list-pcms"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if result.returncode != 0:
            return ready
        for line in result.stdout.splitlines():
            if "a2dpsrc/sink" not in line:
                continue
            match = re.search(
                r"dev_([0-9A-Fa-f]{2}_[0-9A-Fa-f]{2}_[0-9A-Fa-f]{2}_[0-9A-Fa-f]{2}_[0-9A-Fa-f]{2}_[0-9A-Fa-f]{2})",
                line,
            )
            if match:
                ready.add(match.group(1).replace("_", ":").upper())
    except (OSError, subprocess.TimeoutExpired):
        pass
    return ready


def _parse_controller_info():
    rc, out, _ = _run_bt(["show"], timeout=5)
    if rc != 0 or "Controller " not in out:
        return {
            "available": False,
            "powered": False,
            "address": None,
            "name": None,
        }

    addr_match = re.search(r"Controller\s+([0-9A-Fa-f:]{17})", out)
    name_match = re.search(r"^\s*Alias:\s*(.+)$", out, re.MULTILINE)
    if not name_match:
        name_match = re.search(r"^\s*Name:\s*(.+)$", out, re.MULTILINE)
    powered = bool(re.search(r"^\s*Powered:\s*yes\b", out, re.MULTILINE))

    return {
        "available": True,
        "powered": powered,
        "address": addr_match.group(1).upper() if addr_match else None,
        "name": name_match.group(1).strip() if name_match else None,
    }


def _parse_device_list(args, timeout=6):
    rc, out, _ = _run_bt(args, timeout=timeout)
    if rc != 0:
        return []
    devices = {}
    for line in out.splitlines():
        match = DEVICE_LINE_RE.search(line.strip())
        if match:
            mac = match.group(1).upper()
            name = match.group(2).strip()
            devices[mac] = name
    return list(devices.items())


def _is_placeholder_name(name, mac):
    if not name:
        return True
    cleaned = name.strip().upper().replace("-", ":")
    return cleaned == mac.upper()


def _get_device_info(mac, fallback_name="", a2dp_macs=None, selected_mac=""):
    rc, out, _ = _run_bt(["info", mac], timeout=5)
    if rc != 0 or "Device " not in out:
        return {
            "mac": mac,
            "name": fallback_name or mac,
            "paired": False,
            "trusted": False,
            "connected": False,
            "icon": "",
            "is_audio": False,
            "a2dp_ready": mac in (a2dp_macs or set()),
            "selected": mac == selected_mac,
        }

    alias_match = re.search(r"^\s*Alias:\s*(.+)$", out, re.MULTILINE)
    name_match = re.search(r"^\s*Name:\s*(.+)$", out, re.MULTILINE)
    icon_match = re.search(r"^\s*Icon:\s*(.+)$", out, re.MULTILINE)

    name = (
        (name_match.group(1).strip() if name_match else "")
        or (alias_match.group(1).strip() if alias_match else "")
        or fallback_name
        or mac
    )
    icon = icon_match.group(1).strip() if icon_match else ""
    paired = bool(re.search(r"^\s*Paired:\s*yes\b", out, re.MULTILINE))
    trusted = bool(re.search(r"^\s*Trusted:\s*yes\b", out, re.MULTILINE))
    connected = bool(re.search(r"^\s*Connected:\s*yes\b", out, re.MULTILINE))

    has_audio_uuid = AUDIO_SINK_UUID in out.lower() or "audio sink" in out.lower()
    is_audio = has_audio_uuid or icon in AUDIO_ICONS
    a2dp_ready = mac in (a2dp_macs or set())
    if a2dp_ready:
        is_audio = True

    return {
        "mac": mac,
        "name": name,
        "paired": paired,
        "trusted": trusted,
        "connected": connected,
        "icon": icon,
        "is_audio": is_audio,
        "a2dp_ready": a2dp_ready,
        "selected": mac == selected_mac,
    }


def _wait_for_a2dp(mac, timeout_seconds=4.0):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if mac in _list_bluealsa_a2dp_macs():
            return True
        time.sleep(0.4)
    return mac in _list_bluealsa_a2dp_macs()


def _interactive_pair_and_connect(mac):
    """Esegue agent NoInputNoOutput + pair + trust + connect in una sessione bluetoothctl."""
    process = subprocess.Popen(
        [BLUETOOTHCTL],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    def send(cmd):
        if process.stdin:
            process.stdin.write(cmd + "\n")
            process.stdin.flush()

    def read_until(patterns, timeout_seconds):
        deadline = time.monotonic() + timeout_seconds
        collected = []
        fd = process.stdout.fileno()
        while time.monotonic() < deadline:
            remaining = max(0.05, deadline - time.monotonic())
            ready, _, _ = select.select([fd], [], [], min(0.25, remaining))
            if not ready:
                if process.poll() is not None:
                    break
                continue
            line = process.stdout.readline()
            if not line:
                break
            clean = _strip_ansi(line).strip()
            if clean:
                collected.append(clean)
                low = clean.lower()
                for pattern in patterns:
                    if pattern in low:
                        return pattern, collected
        return None, collected

    try:
        time.sleep(0.3)
        send("power on")
        send("agent NoInputNoOutput")
        send("default-agent")
        read_until(["default agent request successful", "agent registered"], 2.0)

        send(f"pair {mac}")
        pair_match, pair_log = read_until(
            [
                "pairing successful",
                "alreadyexists",
                "already exists",
                "failed to pair",
                "not available",
            ],
            16.0,
        )

        # In ogni caso impostiamo trust e tentiamo connect se paired
        send(f"trust {mac}")
        read_until(["trust succeeded", "failed to trust"], 3.0)

        send(f"connect {mac}")
        conn_match, conn_log = read_until(
            [
                "connection successful",
                "failed to connect",
                "not available",
            ],
            12.0,
        )

        send("quit")
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=2)

        return pair_match, conn_match, pair_log + conn_log
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def get_bluetooth_status():
    config = _load_audio_config()
    selected_mac = str(config.get("bluetooth_device") or "").strip().upper()
    output_mode = str(config.get("output", "bluetooth")).strip().lower()

    controller = _parse_controller_info()
    a2dp_macs = _list_bluealsa_a2dp_macs()

    paired_devices = []
    if controller["available"]:
        for mac, name in _parse_device_list(["devices", "Paired"]):
            paired_devices.append(
                _get_device_info(mac, name, a2dp_macs=a2dp_macs, selected_mac=selected_mac)
            )

    # Ordina: selezionato prima, poi audio, poi connessi, poi nome
    paired_devices.sort(
        key=lambda d: (
            0 if d["selected"] else 1,
            0 if d["is_audio"] else 1,
            0 if d["connected"] else 1,
            d["name"].casefold(),
        )
    )

    selected_device = next((d for d in paired_devices if d["mac"] == selected_mac), None)
    if selected_mac and selected_device is None and controller["available"]:
        selected_device = _get_device_info(
            selected_mac,
            selected_mac,
            a2dp_macs=a2dp_macs,
            selected_mac=selected_mac,
        )

    return {
        "ok": True,
        "controller": controller,
        "output_mode": output_mode,
        "selected_mac": selected_mac,
        "selected_device": selected_device,
        "paired_devices": paired_devices,
    }


def scan_devices(payload):
    duration = 10
    if isinstance(payload, dict) and "duration" in payload:
        try:
            duration = int(payload["duration"])
        except (TypeError, ValueError) as error:
            raise ValueError("Durata scansione non valida.") from error
        duration = max(5, min(15, duration))

    with BT_LOCK:
        controller = _parse_controller_info()
        if not controller["available"]:
            raise RuntimeError("Adattatore Bluetooth non rilevato sul Raspberry Pi.")
        if not controller["powered"]:
            _run_bt(["power", "on"], timeout=5)

        # Avvia la scansione temporizzata con bluetoothctl
        _run_bt(["--timeout", str(duration), "scan", "on"], timeout=duration + 8)

        config = _load_audio_config()
        selected_mac = str(config.get("bluetooth_device") or "").strip().upper()
        a2dp_macs = _list_bluealsa_a2dp_macs()

        found = []
        for mac, name in _parse_device_list(["devices"]):
            info = _get_device_info(mac, name, a2dp_macs=a2dp_macs, selected_mac=selected_mac)
            # Nasconde i dispositivi BLE anonimi (solo MAC) non associati e non audio
            if not info["paired"] and not info["is_audio"] and _is_placeholder_name(info["name"], mac):
                continue
            found.append(info)

        found.sort(
            key=lambda d: (
                0 if not d["paired"] else 1,
                0 if d["is_audio"] else 1,
                d["name"].casefold(),
            )
        )

        return {
            "ok": True,
            "duration": duration,
            "devices": found,
        }


def pair_device(payload):
    mac = _validate_mac(payload.get("mac"))
    select_after = bool(payload.get("select", True))

    with BT_LOCK:
        controller = _parse_controller_info()
        if not controller["available"]:
            raise RuntimeError("Adattatore Bluetooth non rilevato.")

        _interactive_pair_and_connect(mac)
        a2dp_ready = _wait_for_a2dp(mac, timeout_seconds=4.0)
        a2dp_macs = _list_bluealsa_a2dp_macs()
        info = _get_device_info(mac, mac, a2dp_macs=a2dp_macs, selected_mac=mac if select_after else "")

        if not info["paired"]:
            raise RuntimeError(
                "Associazione non riuscita. Verifica che lo speaker sia in modalità pairing e riprova."
            )

        if select_after:
            config = _load_audio_config()
            config["bluetooth_device"] = mac
            config["output"] = "bluetooth"
            _save_audio_config(config)

        if info["connected"] and a2dp_ready:
            message = f"Speaker '{info['name']}' associato, connesso e pronto (A2DP)."
        elif info["connected"]:
            message = f"Dispositivo '{info['name']}' associato e connesso."
        else:
            message = (
                f"Dispositivo '{info['name']}' associato e salvato, "
                "ma non ancora connesso. Premi Connetti o riaccendi lo speaker."
            )

        status = get_bluetooth_status()
        status["message"] = message
        return status


def select_device(payload):
    mac = _validate_mac(payload.get("mac"))
    connect_now = bool(payload.get("connect", True))

    with BT_LOCK:
        info = _get_device_info(mac)
        if not info["paired"]:
            raise ValueError("Il dispositivo non è associato. Esegui prima l'associazione.")

        if connect_now and not info["connected"]:
            _run_bt(["trust", mac], timeout=5)
            _run_bt(["connect", mac], timeout=12)
            _wait_for_a2dp(mac, timeout_seconds=3.0)

        config = _load_audio_config()
        config["bluetooth_device"] = mac
        config["output"] = "bluetooth"
        _save_audio_config(config)

        status = get_bluetooth_status()
        status["message"] = f"Speaker attivo impostato su '{info['name']}' ({mac})."
        return status


def connect_device(payload):
    mac = _validate_mac(payload.get("mac"))

    with BT_LOCK:
        _run_bt(["power", "on"], timeout=5)
        _run_bt(["trust", mac], timeout=5)
        rc, out, err = _run_bt(["connect", mac], timeout=14)
        a2dp_ready = _wait_for_a2dp(mac, timeout_seconds=3.5)
        info = _get_device_info(mac, a2dp_macs=_list_bluealsa_a2dp_macs())

        if not info["connected"]:
            detail = (err or out or "").strip().splitlines()
            reason = detail[-1] if detail else "dispositivo non raggiungibile"
            raise RuntimeError(f"Connessione non riuscita ({reason}).")

        status = get_bluetooth_status()
        status["message"] = (
            f"'{info['name']}' connesso (A2DP pronto)."
            if a2dp_ready
            else f"'{info['name']}' connesso."
        )
        return status


def disconnect_device(payload):
    mac = _validate_mac(payload.get("mac"))

    with BT_LOCK:
        _run_bt(["disconnect", mac], timeout=8)
        status = get_bluetooth_status()
        status["message"] = f"Dispositivo {mac} disconnesso."
        return status


def remove_device(payload):
    mac = _validate_mac(payload.get("mac"))

    with BT_LOCK:
        _run_bt(["disconnect", mac], timeout=6)
        rc, out, err = _run_bt(["remove", mac], timeout=8)
        if rc != 0 and "not available" not in (out + err).lower():
            raise RuntimeError("Impossibile rimuovere il dispositivo Bluetooth.")

        config = _load_audio_config()
        if str(config.get("bluetooth_device") or "").strip().upper() == mac:
            config["bluetooth_device"] = ""
            _save_audio_config(config)

        status = get_bluetooth_status()
        status["message"] = f"Dispositivo {mac} rimosso."
        return status


def read_json(handler):
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except (TypeError, ValueError) as error:
        raise ValueError("Dimensione richiesta non valida.") from error

    if length == 0:
        return {}
    if length < 0 or length > MAX_JSON_SIZE:
        raise ValueError("Dimensione richiesta non valida.")

    payload = json.loads(handler.rfile.read(length))
    if not isinstance(payload, dict):
        raise ValueError("Formato JSON non valido.")
    return payload


def handle_get(handler, parsed):
    if parsed.path == "/api/bluetooth/status":
        return get_bluetooth_status()
    return None


def handle_post(handler, parsed):
    payload = read_json(handler)
    if parsed.path == "/api/bluetooth/scan":
        return scan_devices(payload)
    if parsed.path == "/api/bluetooth/pair":
        return pair_device(payload)
    if parsed.path == "/api/bluetooth/select":
        return select_device(payload)
    if parsed.path == "/api/bluetooth/connect":
        return connect_device(payload)
    if parsed.path == "/api/bluetooth/disconnect":
        return disconnect_device(payload)
    if parsed.path == "/api/bluetooth/remove":
        return remove_device(payload)
    return None
