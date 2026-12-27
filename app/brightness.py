#!/usr/bin/env python3

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import hardware_utils

BASE = Path(__file__).resolve().parent
CONFIG = json.loads((BASE / "settings.json").read_text())
SETTINGS = CONFIG.get("brightness", {})

CONFIGURED_BACKLIGHT = SETTINGS.get("backlight_path", "auto")
BACKLIGHT = hardware_utils.resolve_backlight_path(CONFIGURED_BACKLIGHT)
HOST = SETTINGS.get("host", "127.0.0.1")
PORT = int(SETTINGS.get("port", 8081))
MIN_BRIGHTNESS = int(SETTINGS.get("minimum", 64))


def get_backlight():
    """Restituisce il percorso backlight, ritentando il rilevamento se necessario."""
    global BACKLIGHT
    if BACKLIGHT is None or not (BACKLIGHT / "brightness").exists():
        BACKLIGHT = hardware_utils.resolve_backlight_path(CONFIGURED_BACKLIGHT)
    return BACKLIGHT


class Handler(BaseHTTPRequestHandler):

    def send_json(self, status, data):
        body = json.dumps(data).encode()

        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header(
            "Access-Control-Allow-Origin",
            "http://127.0.0.1:8080"
        )
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        backlight = get_backlight()
        if backlight is None:
            self.send_json(503, {"error": "Dispositivo backlight non disponibile"})
            return

        try:
            current = int((backlight / "brightness").read_text().strip())
            maximum = int(
                (backlight / "max_brightness").read_text().strip()
            )
            minimum = max(0, min(MIN_BRIGHTNESS, maximum))

            self.send_json(200, {
                "brightness": current,
                "maximum": maximum,
                "minimum": minimum
            })

        except Exception as error:
            self.send_json(500, {"error": str(error)})

    def do_POST(self):
        backlight = get_backlight()
        if backlight is None:
            self.send_json(503, {"error": "Dispositivo backlight non disponibile"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
            value = int(self.rfile.read(length).decode().strip())

            maximum = int(
                (backlight / "max_brightness").read_text().strip()
            )
            minimum = max(0, min(MIN_BRIGHTNESS, maximum))

            if not minimum <= value <= maximum:
                self.send_json(400, {"error": "Valore fuori intervallo"})
                return

            (backlight / "brightness").write_text(str(value))

            self.send_json(200, {
                "brightness": value,
                "maximum": maximum,
                "minimum": minimum
            })

        except Exception as error:
            self.send_json(400, {"error": str(error)})

    def log_message(self, format, *args):
        pass


server = ThreadingHTTPServer((HOST, PORT), Handler)
print(f"WallClock brightness attivo su {HOST}:{PORT}", flush=True)
server.serve_forever()
