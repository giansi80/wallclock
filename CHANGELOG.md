# Changelog

All notable changes to **WallClock** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2027-01-02

### Added

- **Uptime Kuma `DOWN` Acknowledge Overlay:**
  - Full-screen global alert overlay (`#wallclock-kuma-overlay`) displayed on all pages whenever one or more Uptime Kuma monitors are `DOWN` and unacknowledged, waking the screensaver automatically and listing the offline service(s).
  - Single touch-friendly **ACKNOWLEDGE** button that immediately stops any playing `DOWN` alarm sound, silences the 30-second periodic reminders for those specific monitor IDs, unblocks the screensaver and other audio events, and opens `/monitoring.html`.
  - Per-monitor RAM-backed acknowledgement state (`/tmp/wallclock/kuma-ack.json`) synced across touchscreen and LAN browsers: automatically clears each monitor's acknowledgement as soon as it recovers to `UP`, preserves acknowledgements across transient fetch errors, and immediately re-alerts if a different monitor goes `DOWN`.
  - New HTTP API endpoints `GET /api/uptime-kuma/alerts` and `POST /api/uptime-kuma/acknowledge`.
- **Smart & Adaptive Uptime Kuma Polling:**
  - Automatic detection of `config.autoRefreshInterval` from `/api/status-page/<slug>` (safely bounded to `15–60 s`, defaulting to `30 s` when missing or disabled), with optional simple manual presets (`15 / 30 / 60 s`) in Advanced Settings and a live polling summary row.
  - Adaptive alert polling: automatically accelerates heartbeat checks to `max(10, T // 2)` seconds while any monitor is `PENDING` or `DOWN`, returning to the normal interval `T` immediately on recovery.
  - Hot-reload of Uptime Kuma polling settings and collector interval in `app/collector.py` without restarting services.
- **Localization & Documentation:**
  - Added full English and Italian translations (`app/i18n/en.json`, `app/i18n/it.json`) for polling controls and the `DOWN` Acknowledge overlay.
  - Updated `README.md` and `README.it.md` to document adaptive polling, the `DOWN` Acknowledge overlay, and the new API endpoints.

### Changed

- **Reduced Uptime Kuma HTTP traffic (~50% fewer requests at rest):**
  - Separated `/api/status-page/<slug>` (refreshed every 5 minutes, on configuration changes, or when a new monitor ID appears) from `/api/status-page/heartbeat/<slug>` (polled each cycle).
  - Added conditional HTTP requests using `ETag` / `If-None-Match` (`304 Not Modified`) on both Uptime Kuma endpoints to avoid re-downloading and re-parsing unchanged payloads.
- **Drift-free collector scheduling:**
  - Updated the main loop in `app/collector.py` to schedule ticks on a monotonic clock so configured polling intervals stay accurate instead of drifting with command execution time.

## [1.0.0] - 2027-01-01

First public open-source release of **WallClock**, a local wall/desk clock and system dashboard for **Raspberry Pi 5** built with pure Python (zero external web frameworks) and vanilla HTML/CSS/JavaScript, designed for 5" DSI touchscreen displays (800×480) in kiosk mode.

### Added

- **5" Touchscreen Dashboard (`800×480`, zero-scroll):**
  - Customizable clock with seconds (`small`, `medium`, `large`) and localized full date.
  - Clickable status badges for Local Weather, Sunrise/Sunset, and active Timer / next Alarm.
  - Live CPU temperature, 1-minute load average, RAM usage, and header network status indicator (`NETWORK` / `RETE`).
  - Quick side panel for brightness, clock size, theme, UI language, display schedule, and modal access to Advanced Settings.
- **Multi-language UI (`app/i18n/`) & Zero-Code Extensibility:**
  - Built-in **English** (`en`) and **Italian** (`it`) dictionaries with live switching from the UI and initial language selection in `install.sh` (`--lang`).
  - Automatic discovery of new `app/i18n/<code>.json` dictionaries with safe English fallback.
- **Display Backlight, Themes & HTML5 Screensaver:**
  - Dedicated `wallclock-brightness` service with `/api/brightness` HTTP proxy (also working over LAN) and 24h / scheduled DSI backlight control (`scripts/backlight.sh`).
  - Dark, Light, and **Automatic Sunrise–Sunset** theme powered by an offline NOAA solar algorithm.
  - Optional near-zero-CPU floating-clock HTML5 screensaver with configurable timeout (`1–120 min`), live test, click-absorbing touch wake, and automatic wake on Uptime Kuma `DOWN`.
- **Alarms, Timers & Hourly Chime:**
  - One-tap preset and custom timers synced in RAM (`/tmp/wallclock/alarms-state.json`) across touchscreen and LAN browsers.
  - Persistent repeating alarms (`app/settings.json`) with configurable Snooze (`1–30 min`), full-screen touch **STOP / SNOOZE** overlay, and 5-minute safety auto-stop.
  - Scheduled hourly chime with per-hour sound overrides.
- **Dual-Output Audio Engine with Priority & Fallback:**
  - Central Unix-socket audio manager (`wallclock-audio-manager`) enforcing playback priority: Uptime Kuma alerts > Alarms & Timers > Hourly chime > manual MIDI/Pattern playback.
  - Native **GPIO18 passive buzzer** (PWM PIO) plus optional **Bluetooth A2DP speaker** (in-UI scanning, pairing, connection and selection via BlueALSA) with automatic buzzer fallback.
- **Custom Sound Patterns & MIDI Player:**
  - Touch-friendly `.txt` sound pattern manager and editor with live validation, buzzer/BT playback, and continuous loop (10-minute safety cap), documented in `docs/PATTERNS.md` and `docs/PATTERNS.it.md`.
  - MIDI file library (`.mid` / `.midi`, up to 20 MiB) played on Bluetooth A2DP speakers via FluidSynth.
- **Optional Integrations (zero external calls when disabled):**
  - **Local Weather** via Open-Meteo (free, no API key): city search, current conditions, sunrise/sunset, next 12 hours, and 5-day forecast.
  - **Uptime Kuma Monitoring** via any public Status Page URL with automatic API endpoint derivation and audible `PENDING` / `DOWN` alerts.
- **System Diagnostics:**
  - Hardware info, `vcgencmd` throttling/undervoltage flags, OS & network status, storage usage, APT repositories, and auto-discovery of all `wallclock-*` `systemd` units.
- **Idempotent Installer & Documentation:**
  - `install.sh` for Raspberry Pi 5 / Debian 13 (Trixie) setting up APT dependencies, hardware groups, `dtoverlay=pwm-pio,gpio=18`, initial configs, and parameterized `systemd` units.
  - RAM-backed live telemetry (`/tmp/wallclock/`) to reduce microSD wear.
  - Bilingual documentation (`README.md`, `README.it.md`, `docs/PATTERNS.md`, `docs/PATTERNS.it.md`), hardware & UI photo gallery (`docs/images/`), Apache License 2.0 (`LICENSE`, `NOTICE`), and `.github/FUNDING.yml`.

[1.1.0]: https://github.com/giansi80/wallclock/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/giansi80/wallclock/releases/tag/v1.0.0
