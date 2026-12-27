#!/bin/sh

xset -dpms
xset s off
xset s noblank

openbox-session &

exec chromium \
  --no-first-run \
  --noerrdialogs \
  --disable-infobars \
  --kiosk \
  http://127.0.0.1:8080/dashboard.html
