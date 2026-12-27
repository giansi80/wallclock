#!/usr/bin/env python3
"""Client IPC per il gestore audio centrale di WallClock."""

import json
import socket

SOCKET_PATH = "/run/wallclock-audio/manager.sock"
SOCKET_TIMEOUT = 3.0


def send_command(command, **parameters):
    """Invia un comando JSON al gestore audio e restituisce la risposta."""
    message = {
        "command": command,
        **parameters,
    }

    payload = (json.dumps(message) + "\n").encode("utf-8")

    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(SOCKET_TIMEOUT)
        client.connect(SOCKET_PATH)
        client.sendall(payload)

        response = bytearray()

        while b"\n" not in response:
            chunk = client.recv(4096)
            if not chunk:
                break
            response.extend(chunk)

    if not response:
        raise RuntimeError("Il gestore audio non ha restituito una risposta.")

    result = json.loads(response.split(b"\n", 1)[0].decode("utf-8"))

    if not result.get("ok", False):
        raise RuntimeError(result.get("error", "Comando audio non riuscito."))

    return result
