#!/bin/sh

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
APP_DIR="$(dirname -- "$SCRIPT_DIR")/app"
SETTINGS="$APP_DIR/settings.json"

# Risolve il file bl_power dal percorso configurato in settings.json (o auto-detect)
BACKLIGHT="$(python3 - "$APP_DIR" "$SETTINGS" <<'PY'
import json
import sys

sys.path.insert(0, sys.argv[1])
import hardware_utils

configured = "auto"
try:
    with open(sys.argv[2], encoding="utf-8") as f:
        configured = json.load(f).get("brightness", {}).get("backlight_path", "auto")
except (OSError, ValueError, AttributeError):
    pass

device = hardware_utils.resolve_backlight_path(configured, require_bl_power=True)
if device is None:
    sys.exit(1)
print(device / "bl_power")
PY
)" || {
    echo "Dispositivo retroilluminazione (bl_power) non trovato" >&2
    exit 1
}

case "$1" in
    on)
        echo 0 > "$BACKLIGHT"
        ;;
    off)
        echo 4 > "$BACKLIGHT"
        ;;
    auto)
        STATE="$(python3 - "$SETTINGS" <<'PY'
import json
import sys
from datetime import datetime

with open(sys.argv[1], encoding="utf-8") as f:
    display = json.load(f)["display"]

mode = display["mode"]

if mode == "always":
    print(0)
elif mode == "schedule":
    now = datetime.now().strftime("%H:%M")
    on_time = display["on_time"]
    off_time = display["off_time"]

    if on_time < off_time:
        active = on_time <= now < off_time
    elif on_time > off_time:
        active = now >= on_time or now < off_time
    else:
        raise ValueError("Orari di programmazione non validi")

    print(0 if active else 4)
else:
    raise ValueError("Modalità display non valida")
PY
)" || exit 1

        case "$STATE" in
            0|4) echo "$STATE" > "$BACKLIGHT" ;;
            *) echo "Stato retroilluminazione non valido" >&2; exit 1 ;;
        esac
        ;;
    *)
        echo "Uso: $0 on|off|auto" >&2
        exit 1
        ;;
esac
