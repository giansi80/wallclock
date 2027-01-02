# WallClock

> **Language / Lingua:** **English** · [Italiano (README.it.md)](README.it.md)

A local wall/desk clock and system dashboard for **Raspberry Pi 5**, designed to run in kiosk mode on a 5" DSI touchscreen display (800×480) using **pure Python** (zero external web frameworks) and vanilla HTML/CSS/JavaScript.

WallClock combines a customizable clock, Raspberry Pi telemetry and diagnostics, scheduled display backlight control, multi-language interface (**English** and **Italian**, extensible via single JSON files), alarms & timers, hourly chime and custom sound patterns on a **GPIO18 passive buzzer**, plus **optional** modules configured entirely through the web UI: **Bluetooth A2DP speaker** (with in-UI scanning/pairing and MIDI playback), **Local Weather** (Open-Meteo, no API key), **HTML5 Screensaver**, and **Uptime Kuma monitoring** with audible alerts.

> **License:** released under the open source [Apache License 2.0](LICENSE).

---

## Gallery

### Hardware and wiring

| Front view (5" DSI display) | Rear view (Raspberry Pi 5 + Waveshare PoE HAT) |
| :---: | :---: |
| ![WallClock front view](docs/images/01.front_hw.jpg) | ![WallClock rear hardware](docs/images/02.rear_hw.png) |

| Passive buzzer module (MH-FMD) | GPIO wiring (Pin 1, 6, 12) | Buzzer pins (`GND`, `I/O`, `VCC`) |
| :---: | :---: | :---: |
| ![Passive buzzer MH-FMD](docs/images/08-buzzer.jpg) | ![Raspberry Pi 5 GPIO wiring](docs/images/03.wiring_hw.jpg) | ![Buzzer module wiring](docs/images/04.wiring_hw.jpg) |

### Web interface

| Dashboard (dark theme) | Uptime Kuma Monitoring |
| :---: | :---: |
| ![Dashboard dark theme](docs/images/09.dashboard-dark.png) | ![Uptime Kuma Monitoring](docs/images/10.monitoring-dark.png) |

| System Diagnostics | Local Weather |
| :---: | :---: |
| ![System Diagnostics](docs/images/11.diagnostic-dark.png) | ![Local Weather](docs/images/12.weather-dark.png) |

### Live 5" touchscreen display

| Dashboard (light theme) | Quick settings (light theme) | Quick settings (dark theme) |
| :---: | :---: | :---: |
| ![Dashboard light theme on display](docs/images/05.dashboard-light.jpg) | ![Quick settings light theme](docs/images/06.settings-light.jpg) | ![Quick settings dark theme](docs/images/07-settings-dark.jpg) |

---

## 1. Hardware, requirements and bill of materials

WallClock is built around a Raspberry Pi 5 with a DSI display and a passive buzzer. Below is the breakdown of **required** components, **optional** integrations, and the **author's reference build**.

### Minimum requirements (mandatory)

| Component | Minimum spec | Notes |
|---|---|---|
| **Single Board Computer** | Raspberry Pi 5 (4 GB or 8 GB RAM) | 4 GB is more than enough (entire dashboard + Chromium kiosk uses < 1 GB RAM) |
| **Storage** | microSD ≥ 16 GB (32 GB recommended) | Live telemetry is written to RAM (`/tmp/wallclock/`) to reduce microSD wear |
| **Power supply** | USB-C 5 V / 5 A PSU (or PoE+ HAT) | Any stable power supply meeting Raspberry Pi 5 specs |
| **Display** | 5" DSI touchscreen 800×480 with `sysfs` backlight support | Auto-detected in `/sys/class/backlight/*` |
| **Passive buzzer** | Passive module (e.g. MH-FMD) driven via PWM on **GPIO18** | Guarantees hourly chime, custom patterns and alerts even without a Bluetooth speaker |
| **Operating system** | Raspberry Pi OS Lite / Debian 13 (Trixie) arm64 | No full desktop environment needed (uses Xorg + Openbox + Chromium kiosk) |
| **Network** | Ethernet (`eth0`) or Wi-Fi (`wlan0`) | Interface auto-detected (`interface: "auto"`) |

### Optional components and integrations

| Component | Purpose |
|---|---|
| **PoE+ HAT** | Powers both Raspberry Pi 5 and the DSI display over a single Ethernet cable |
| **Bluetooth A2DP speaker** | Enables MIDI playback (via FluidSynth), polyphonic patterns and higher-quality alerts; scanned and paired directly from **Advanced Settings** (automatic buzzer fallback when off/disconnected) |
| **External USB flash drive** | Useful for storing MIDI/pattern libraries or local backups on dedicated partitions |
| **Uptime Kuma** | External instance reachable by WallClock with a **public Status Page** to show monitors and trigger `PENDING` / `DOWN` audio alerts |

### Author's reference build

| Component | Model used |
|---|---|
| Computer | Raspberry Pi 5 · 8 GB RAM |
| Operating system | Debian GNU/Linux 13 (Trixie), arm64 |
| microSD | 32 GB |
| Display | Freenove FNK0078A, 5" DSI touchscreen (800×480) |
| Power | Waveshare PoE HAT (H) |
| Passive buzzer | MH-FMD module connected to GPIO18 |
| Optional storage | SanDisk USB 3.2 Gen 1 flash drive (dedicated partitions for media, archive and backups) |
| Optional audio | Bluetooth A2DP speaker (via BlueALSA) |

### Passive buzzer wiring (GPIO18)

| Wire (e.g. MH-FMD) | Raspberry Pi 5 pin |
|---|---|
| Red (`VCC`) | Physical pin 1 — `3.3 V` |
| Signal (`I/O`) | Physical pin 12 — `GPIO18` |
| Black (`GND`) | Physical pin 6 — `GND` |

On Raspberry Pi 5, PWM on GPIO18 is enabled via PWM PIO in `/boot/firmware/config.txt` (handled automatically by `install.sh`):

```ini
dtoverlay=pwm-pio,gpio=18
```

---

## 2. Quick installation

On a **Raspberry Pi 5** running **Raspberry Pi OS / Debian 13 (Trixie)**:

```bash
git clone https://github.com/giansi80/wallclock.git
cd wallclock
sudo ./install.sh
```

`install.sh` is **idempotent** and never overwrites existing configuration files (`app/settings.json` and `audio/config.json`). In detail:

1. Installs official Debian 13 dependencies via APT:
   - **Core & audio:** `python3`, `python3-mido`, `curl`, `bluez`, `bluez-alsa-utils`, `libasound2-plugin-bluez`, `alsa-utils`, `fluidsynth`, `fluid-soundfont-gm`, `raspi-utils-core`
   - **Graphical kiosk:** `xserver-xorg`, `xinit`, `x11-xserver-utils`, `openbox`, `chromium`
2. Adds the target user to the required hardware groups (`video`, `gpio`, `audio`, `input`, `render`).
3. Appends `dtoverlay=pwm-pio,gpio=18` to `/boot/firmware/config.txt` if missing.
4. Lets you choose the initial UI language (interactive prompt on fresh installs or via `--lang`, defaulting to `en`), creates `audio/media/midi` and `audio/media/patterns`, and initializes `app/settings.json` and `audio/config.json` from `*.example.json`.
5. Configures a minimal sudoers rule `/etc/sudoers.d/wallclock-vcgencmd` to read power/throttling status (`vcgencmd get_throttled`).
6. Generates all `systemd` units in `/etc/systemd/system/` from the parameterized templates in `systemd/` (with real user, home and install path), enables and starts them.

### Useful `install.sh` options

```bash
sudo ./install.sh --user pi          # Explicitly set the service user
sudo ./install.sh --host 0.0.0.0     # Expose dashboard on the local network (fresh install only)
sudo ./install.sh --lang it          # Set initial UI language (e.g. en, it; fresh install only)
sudo ./install.sh --no-kiosk         # Install without Xorg/Chromium (web, collector & audio only)
sudo ./install.sh --no-apt           # Skip apt-get update/install
./install.sh --dry-run               # Simulate installation without modifying the system
```

> If `dtoverlay=pwm-pio,gpio=18` is added for the first time, reboot the Raspberry Pi (`sudo reboot`) to activate `/sys/class/pwm/pwmchip0/pwm0`.

---

## 3. Project structure

```text
wallclock/
│
├── install.sh
├── CHANGELOG.md
├── LICENSE
├── NOTICE
├── README.md
├── README.it.md
│
├── docs/
│   ├── PATTERNS.md
│   ├── PATTERNS.it.md
│   └── images/
│       ├── 01.front_hw.jpg
│       ├── 02.rear_hw.png
│       ├── 03.wiring_hw.jpg
│       ├── 04.wiring_hw.jpg
│       ├── 05.dashboard-light.jpg
│       ├── 06.settings-light.jpg
│       ├── 07-settings-dark.jpg
│       ├── 08-buzzer.jpg
│       ├── 09.dashboard-dark.png
│       ├── 10.monitoring-dark.png
│       ├── 11.diagnostic-dark.png
│       └── 12.weather-dark.png
│
├── app/
│   ├── server.py
│   ├── collector.py
│   ├── brightness.py
│   ├── i18n.py
│   ├── i18n.js
│   ├── hardware_utils.py
│   ├── kuma_utils.py
│   ├── weather_utils.py
│   ├── alarms_api.py
│   ├── bluetooth_api.py
│   ├── sounds_api.py
│   ├── midi_api.py
│   ├── patterns_api.py
│   ├── settings.example.json
│   ├── settings.json
│   ├── i18n/
│   │   ├── en.json
│   │   └── it.json
│   ├── dashboard.html / style.css / script.js
│   ├── diagnostics.html / diagnostics.css / diagnostics.js
│   ├── monitoring.html / monitoring.css / monitoring.js
│   ├── weather.html / weather.css / weather.js
│   ├── alarms.html / alarms.css / alarms.js
│   ├── midi.html / midi.css / midi.js
│   ├── patterns.html / patterns.css / patterns.js
│   ├── settings.html / settings.css / settings.js
│   ├── header-status.js
│   └── templates/
│       ├── header.html
│       ├── footer.html
│       ├── dashboard-actions.html
│       ├── diagnostics-actions.html
│       ├── monitoring-actions.html
│       ├── weather-actions.html
│       ├── alarms-actions.html
│       ├── midi-actions.html
│       ├── patterns-actions.html
│       └── settings-actions.html
│
├── audio/
│   ├── audio.py
│   ├── events.py
│   ├── manager.py
│   ├── manager_client.py
│   ├── midi_player.py
│   ├── pattern_parser.py
│   ├── pattern_player.py
│   ├── patterns.py
│   ├── config.example.json
│   └── config.json
│
├── scripts/
│   ├── kiosk.sh
│   └── backlight.sh
│
└── systemd/
    ├── wallclock-web.service.template
    ├── wallclock-collector.service.template
    ├── wallclock-brightness.service.template
    ├── wallclock-pwm-init.service.template
    ├── wallclock-audio-manager.service.template
    ├── wallclock-audio.service.template
    ├── wallclock-kiosk.service.template
    ├── wallclock-display-schedule.service.template
    ├── wallclock-display-check.service.template
    ├── wallclock-display-check.timer.template
    ├── wallclock-display-on.service.template
    └── wallclock-display-off.service.template
```

### Root and `docs/`

| File | Purpose |
|---|---|
| `install.sh` | Idempotent installer for Raspberry Pi 5 / Debian 13 (APT packages, groups, PWM GPIO18, initial language/configs and systemd units) |
| `CHANGELOG.md` | Release history and notable changes for each version |
| `LICENSE` | Full text of the Apache License 2.0 |
| `NOTICE` | Author attribution notice per Section 4(d) of Apache License 2.0 |
| `README.md` / `README.it.md` | Main project documentation (English / Italian) |
| `docs/PATTERNS.md` / `docs/PATTERNS.it.md` | Complete `.txt` sound pattern language specification and guide (English / Italian) |
| `docs/images/` | Photo gallery of hardware, GPIO buzzer wiring, live display photos and web UI screenshots |

### `app/` (Web server, APIs, localization & UI)

| File | Purpose |
|---|---|
| `server.py` | Local HTTP server, HTML template engine, synchronous i18n bootstrap injection, automatic CSS/JS cache-busting, `/api/brightness` proxy and API router |
| `collector.py` | Periodic collector for system, network, storage, diagnostics, weather and Uptime Kuma data in `/tmp/wallclock/data.json` |
| `brightness.py` | Dedicated local service for DSI display backlight brightness (port `8081`) |
| `i18n.py` / `i18n.js` / `i18n/*.json` | Lightweight pure-Python + vanilla-JS localization engine with automatic discovery of `app/i18n/*.json` dictionaries and English fallback |
| `hardware_utils.py` | Auto-detection and configurable resolution for display backlight, network interface and storage mountpoints |
| `kuma_utils.py` | Validation of public Uptime Kuma Status Page URLs, automatic API endpoint derivation and adaptive polling interval calculation |
| `weather_utils.py` | City geocoding & Local Weather via Open-Meteo (no API key) plus offline NOAA astronomical Sunrise–Sunset calculation |
| `alarms_api.py` | Persistent alarms (`settings.json`), RAM-backed timers/snooze (`/tmp/wallclock/alarms-state.json`) and HTTP API |
| `bluetooth_api.py` | Bluetooth API: adapter/speaker status, scan, `pair`/`trust`/`connect`, disconnect, remove and speaker selection |
| `sounds_api.py` | API for general audio settings, default sounds, per-hour overrides and sound previews |
| `midi_api.py` | API for folder browsing, uploading, deleting and playing MIDI files |
| `patterns_api.py` | API for listing, editing, live validation, uploading, deleting and playing `.txt` patterns |
| `settings.example.json` | Clean initial configuration template (English default; copied to `settings.json` by `install.sh`) |
| `settings.json` | Local persistent application configuration (git-ignored) |
| `header-status.js` | Shared script loaded on all pages: MIDI indicator, theme sync (including Automatic Sunrise–Sunset), HTML5 floating-clock screensaver, global STOP/SNOOZE alarm overlay, global Uptime Kuma `DOWN` Acknowledge overlay, and 30 s cursor/scrollbar auto-hide |
| `*.html`, `*.css`, `*.js`, `templates/*` | Pure HTML/CSS/vanilla JS pages (`dashboard`, `diagnostics`, `monitoring`, `weather`, `alarms`, `midi`, `patterns`, `settings`) with no build step |

### `audio/`, `scripts/` and `systemd/`

| Path | Purpose |
|---|---|
| `audio/audio.py` | Audio engine for hourly chimes and alerts with automatic selection between Bluetooth (BlueALSA) and GPIO18 PWM buzzer |
| `audio/events.py` | Hourly chime scheduler, alarms/timers/snooze trigger (5-min safety auto-stop) and Uptime Kuma alert monitor |
| `audio/manager.py` / `manager_client.py` | Central Unix-socket audio manager enforcing playback priority between alarms, chimes, patterns and MIDI |
| `audio/midi_player.py` | MIDI playback via FluidSynth exclusively on Bluetooth A2DP speakers |
| `audio/pattern_parser.py` / `pattern_player.py` | Parser, validator and synthesizer for `.txt` sound patterns on GPIO18 buzzer or Bluetooth speaker |
| `audio/patterns.py` | Built-in default sequences (`hourly`, `pending`, `down`, `alarm`, `timer`) tuned for Bluetooth and buzzer |
| `audio/config.example.json` / `config.json` | Audio configuration template and local persistent file (git-ignored) |
| `scripts/kiosk.sh` / `backlight.sh` | Openbox + Chromium kiosk launcher and manual/scheduled DSI backlight control |
| `systemd/*.template` | Parameterized `systemd` unit and timer templates (`{{USER}}`, `{{GROUP}}`, `{{HOME}}`, `{{INSTALL_DIR}}`) |

---

## 4. Web interface features

### Dashboard (`/dashboard.html`)
Designed for a 5" 800×480 display with zero scrolling:
- Clock with seconds (small / medium / large) and localized full date.
- Subtle clickable badges for Weather, Sunrise/Sunset and active Timer/next Alarm.
- CPU temperature, 1-minute load average and RAM usage percentage.
- Header network status indicator (`NETWORK` / `RETE` with live online/offline dot).
- Quick side panel for brightness, clock size, theme (dark, light or automatic Sunrise–Sunset), **interface language**, display schedule, and shortcuts to **Local Weather**, **Alarms & Timer** and **Advanced Settings** (opened in a modal over the dashboard).

### Diagnostics (`/diagnostics.html`)
Scrollable overview of the Raspberry Pi status:
- **Hardware:** model, hostname, architecture, temperature, CPU frequency, RAM, 1/5/15-min load and throttling/undervoltage flags (`vcgencmd`).
- **OS & network:** distribution, kernel, Python version, uptime, reboot-required indicator (`/run/reboot-required`), interface, link speed, MAC, gateway and IPv4/IPv6 addresses.
- **Storage:** used/available space on `/` and configured or auto-detected mountpoints.
- **APT repositories:** enabled `.sources` and `.list` repositories.
- **WallClock services:** auto-discovery of all `wallclock-*` `systemd` units and timers.

### Uptime Kuma Monitoring (`/monitoring.html` — optional)
- When enabled and configured in Advanced Settings with a **public Status Page URL** (e.g. `https://monitoring.example.com/status/general`), WallClock derives `/api/status-page/<slug>` and `/api/status-page/heartbeat/<slug>` automatically and displays every monitor (status, ping, 24h uptime).
- **Smart & adaptive polling:** in the default *Automatic* mode, WallClock reads the Status Page's `autoRefreshInterval` (safely bounded to `15–60 s`, with optional manual presets `15 / 30 / 60 s`), refreshes the monitor list (`config` API) only every 5 minutes using `ETag` conditional requests, and automatically speeds up heartbeat checks to `max(10, T // 2)` seconds while any monitor is `PENDING` or `DOWN` before returning to normal on recovery.
- **Global `DOWN` Acknowledge overlay:** when a monitor goes `DOWN`, a full-screen touch alert wakes the screensaver and shows the offline service(s) with a single **ACKNOWLEDGE** button that immediately silences the 30 s audible reminders for those monitor IDs (synced across all browsers via RAM `/tmp/wallclock/kuma-ack.json`) and opens `/monitoring.html`. New `DOWN` monitors still alert immediately, and acknowledgements clear automatically as soon as each monitor recovers to `UP`.
- When disabled or unconfigured, the collector makes zero external calls and displays a concise setup guide.

### Local Weather (`/weather.html` — optional)
Powered by **Open-Meteo** (free, no API key or account):
- Search any city from Advanced Settings; displays current weather, feels-like, min/max, **sunrise & sunset**, humidity, wind, pressure, precipitation, **next 12 hours** and **next 5 days**.
- Shows a subtle clickable badge on the Dashboard when active.
- The saved location also powers the offline **Automatic Sunrise–Sunset theme** (NOAA solar algorithm).

### Alarms & Timer (`/alarms.html`)
- **Quick & custom timers:** one-tap presets (`1`, `3`, `5`, `10`, `15`, `30 min`) or `h:m:s`, label, pause/resume/cancel; synced in RAM (`/tmp/wallclock/alarms-state.json`) across touchscreen and LAN browsers.
- **Scheduled alarms:** stored in `app/settings.json` with `HH:MM`, label, repeat schedule (*Once*, individual weekdays, *Mon–Fri*, *Weekend*, *Every day*) and Snooze duration (`1–30 min`).
- **Sounds & safe fallback:** choose built-in `alarm`/`timer` sounds, any `.txt` **Pattern**, or any **MIDI** (automatically falls back to the GPIO18 buzzer if the Bluetooth speaker is off/disconnected).
- **Priority & safety:** always ring (even with the display off), override the hourly chime, wake the Screensaver with a full-screen touch **STOP / SNOOZE** overlay, and auto-stop after **5 minutes**.

### MIDI (`/midi.html`)
Manage and play `.mid` / `.midi` files stored in `audio/media/midi/` (max 20 MiB per file) via **FluidSynth** exclusively on a Bluetooth A2DP speaker.

### Patterns (`/patterns.html`)
Manage, edit (with touch-friendly snippets and live validation) and play custom `.txt` sound patterns stored in `audio/media/patterns/` on **BUZZER** (GPIO18 PWM) or **BT** (Bluetooth speaker), with optional **Continuous loop** (10-min safety cap).
- See the dedicated language specification and examples: **[Sound Pattern Language Guide (`docs/PATTERNS.md`)](docs/PATTERNS.md)**.

### Advanced Settings (`/settings.html`)
- **Display & interface:** brightness (via `/api/brightness` proxy, also working over LAN), clock size, theme (**Dark**, **Light**, **Automatic Sunrise–Sunset**), **interface language** (`English`, `Italiano`, or any added dictionary in `app/i18n/`), and 24h/scheduled display hours.
- **HTML5 Screensaver (optional):** near-zero CPU black screen with floating clock (`1–30 min` timeout), seconds/date/weather toggles, live **Test now**, click-absorbing touch wake, and automatic wake on Uptime Kuma `DOWN`.
- **Local Weather**, **Uptime Kuma**, **General Audio & Volumes**, **Bluetooth Speaker Pairing**, and **Default Sounds / 24-Hour Overrides**.

---

## 5. Extending localization (`app/i18n/`)

WallClock supports multi-language UI out of the box (`en` and `it`), and adding a new language requires **no code changes**:

1. Copy [app/i18n/en.json](app/i18n/en.json) to `app/i18n/<code>.json` (e.g. `app/i18n/de.json`, `app/i18n/fr.json`, `app/i18n/es.json`).
2. Update the `_meta` header (`code`, `name`, `native_name`, `locale`) and translate the string values.
3. The new language is **auto-discovered immediately** by `app/i18n.py`, appears in both language dropdowns (Dashboard quick panel & Advanced Settings) and in `install.sh`, and any missing keys safely fall back to English.

---

## 6. Architecture, services and audio priority

### `systemd` units

| Unit | Purpose |
|---|---|
| `wallclock-web.service` | Local HTTP server & dashboard API (port `8080`) |
| `wallclock-collector.service` | Collects system, network, storage, weather & Uptime Kuma data in `/tmp/wallclock/data.json` (RAM) |
| `wallclock-brightness.service` | Dedicated display brightness service (port `8081`, `SupplementaryGroups=video`) |
| `wallclock-pwm-init.service` | Initializes PWM0 (`/sys/class/pwm/pwmchip0/pwm0`) on GPIO18 |
| `wallclock-audio-manager.service` | Central audio coordinator over Unix socket `/run/wallclock-audio/manager.sock` |
| `wallclock-audio.service` | Hourly chime scheduler, alarm/timer trigger and Uptime Kuma alert monitor |
| `wallclock-kiosk.service` | Launches Xorg, Openbox and full-screen Chromium on `tty1` |
| `wallclock-display-schedule.service` | Applies initial display backlight schedule at boot |
| `wallclock-display-check.timer` | Periodic timer (every 30 s) running `wallclock-display-check.service` |
| `wallclock-display-on.service` / `off.service` | Manual display backlight on/off (`backlight.sh on|off`) |

### Audio priority and fallback
1. **Uptime Kuma alarms (`DOWN` / `PENDING`):** highest priority; interrupt any playback. While any unacknowledged monitor is `DOWN`, repeats every 30 s until **ACKNOWLEDGE** or recovery.
2. **Alarms & Timers:** override hourly chimes, MIDI and manual patterns; repeat until **STOP** / **SNOOZE** with a `5-minute` safety auto-stop.
3. **Hourly chime:** respects the display-on schedule; interrupts manual MIDI or pattern playback.
4. **Manual MIDI / Pattern playback:** allowed when no alarm, alert or timer is ringing.
- **Automatic fallback:** if an event/alarm uses a MIDI while the Bluetooth speaker is off/disconnected (or in *Buzzer only* mode), it automatically falls back to the built-in GPIO18 buzzer sound; `.txt` patterns in automatic events automatically switch to the buzzer.

---

## 7. Configuration and HTTP API (`http://127.0.0.1:8080`)

Both `app/settings.json` and `audio/config.json` are saved atomically by the APIs and reloaded dynamically without restarting services.

| Area | Method | Endpoint | Description |
|---|---|---|---|
| **Data** | `GET` | `/data.json` | Real-time JSON snapshot generated in RAM by the collector |
| **Brightness** | `GET` / `POST` | `/api/brightness` | Proxy to `wallclock-brightness` |
| **Display** | `GET` / `POST` | `/api/display-settings` | `always` / `schedule` display mode and hours |
| **Language** | `GET` / `POST` | `/api/language-settings` | Active language, available dictionaries in `app/i18n/` and live bundle |
| **Screensaver** | `GET` / `POST` | `/api/screensaver-settings` | Enable/disable, timeout (`1–120 min`) and display options |
| **Theme** | `GET` / `POST` | `/api/theme-settings` | Theme mode (`dark`, `light`, `auto` Sunrise–Sunset) and computed effective theme |
| **Weather** | `GET` / `POST` | `/api/weather/settings`, `/api/weather/search` | Local Weather settings and Open-Meteo city search |
| **Alarms & Timer** | `GET` / `POST` | `/api/alarms/status`, `/api/alarms/{save,toggle,delete,dismiss,snooze,cancel-snooze,test}`, `/api/timers/{start,pause,resume,cancel}` | Alarms, timers, snooze, sound preview and stop |
| **Uptime Kuma** | `GET` / `POST` | `/api/uptime-kuma-settings`, `/api/uptime-kuma/alerts`, `/api/uptime-kuma/acknowledge` | Enable/disable, public Status Page URL, adaptive polling settings and per-monitor `DOWN` Acknowledge |
| **General Audio** | `GET` / `POST` | `/api/audio/settings` | Enable flags, output mode (`bluetooth`/`buzzer`), volume and MIDI gain |
| **Bluetooth** | `GET` / `POST` | `/api/bluetooth/{status,scan,pair,select,connect,disconnect,remove}` | Adapter/speaker status, discovery, pairing (`NoInputNoOutput`) and selection |
| **Sounds** | `GET` / `POST` | `/api/sounds/{settings,test,stop}` | Default sounds, per-hour overrides, preview and stop |
| **MIDI** | `GET` / `POST` | `/api/midi`, `/api/midi/{status,availability,folder,delete,delete-folder,upload,play,stop}` | MIDI library management and Bluetooth playback |
| **Patterns** | `GET` / `POST` | `/api/patterns`, `/api/patterns/{content,status,availability,validate,save,upload,delete,play,stop}` | `.txt` pattern management, live validation and playback |

---

## 8. Maintenance and quick diagnostics

Check service status:
```bash
systemctl is-active \
  wallclock-web.service \
  wallclock-collector.service \
  wallclock-brightness.service \
  wallclock-audio-manager.service \
  wallclock-audio.service \
  wallclock-kiosk.service \
  wallclock-display-check.timer
```

Inspect logs:
```bash
journalctl -u wallclock-web.service -u wallclock-collector.service -n 50 --no-pager
journalctl -u wallclock-pwm-init.service -u wallclock-audio-manager.service -u wallclock-audio.service -n 50 --no-pager
```

Manually test built-in sounds or display backlight:
```bash
python3 audio/audio.py hourly
sudo ./scripts/backlight.sh on
sudo ./scripts/backlight.sh off
sudo ./scripts/backlight.sh auto
```

---

## 9. Future roadmap

Planned developments and optional extensions for upcoming releases:
- **Dedicated 3D-printable enclosure:** a custom case is currently being designed to house the 5" DSI display, Raspberry Pi 5 (with optional PoE+ HAT) and passive buzzer; ready-to-print 3D models (`.stl` / `.3mf`, and optionally `.step` for customization) will be published in this repository.
- **GPIO / I2C environmental sensors** (e.g. BME280, SHT31, AHT20) to display indoor temperature and humidity on Dashboard and Diagnostics.
- **Automatic night-time dimming** of display brightness.

---

## 10. Author and License

- **Author:** Gianluca Francesco Signorotto
- **Website:** [https://www.eritrium.org](https://www.eritrium.org)
- **Contact:** info@eritrium.org

Copyright © 2026–2027 Gianluca Francesco Signorotto.

Distributed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) and [NOTICE](NOTICE) for full details.
