# WallClock

> **Lingua / Language:** [English (README.md)](README.md) · **Italiano**

Dashboard e orologio da parete/scrivania locale per **Raspberry Pi 5**, progettata per funzionare in modalità kiosk su display touchscreen DSI da 5" (800×480) con **Python puro** (zero framework web esterni) e HTML/CSS/JavaScript vanilla.

WallClock integra orologio, telemetria e diagnostica del Raspberry Pi, gestione della retroilluminazione a fasce orarie, interfaccia multilingua (**Inglese** e **Italiano**, estendibile con un singolo file JSON), sveglie e timer, suoneria oraria e pattern sonori personalizzati su **buzzer passivo GPIO18**, più moduli **facoltativi** configurabili interamente da interfaccia web: **speaker Bluetooth A2DP** (con scansione e pairing da UI e riproduzione file MIDI), **Meteo locale** (Open-Meteo, senza API key), **Salvaschermo HTML5** e **monitoraggio Uptime Kuma** con allarmi sonori.

> **Licenza:** rilasciato sotto licenza open source [Apache License 2.0](LICENSE).

---

## Galleria

### Hardware e cablaggio

| Vista frontale (display DSI 5") | Vista posteriore (Raspberry Pi 5 + Waveshare PoE HAT) |
| :---: | :---: |
| ![Vista frontale WallClock](docs/images/01.front_hw.jpg) | ![Vista posteriore hardware](docs/images/02.rear_hw.png) |

| Modulo buzzer passivo MH-FMD | Collegamento GPIO (Pin 1, 6, 12) | Cablaggio pin `GND`, `I/O`, `VCC` |
| :---: | :---: | :---: |
| ![Modulo buzzer passivo MH-FMD](docs/images/08-buzzer.jpg) | ![Collegamento GPIO Raspberry Pi 5](docs/images/03.wiring_hw.jpg) | ![Cablaggio sul modulo buzzer](docs/images/04.wiring_hw.jpg) |

### Interfaccia web

| Dashboard (tema scuro) | Monitoraggio Uptime Kuma |
| :---: | :---: |
| ![Dashboard tema scuro](docs/images/09.dashboard-dark.png) | ![Monitoraggio Uptime Kuma](docs/images/10.monitoring-dark.png) |

| Diagnostica di sistema | Meteo locale |
| :---: | :---: |
| ![Diagnostica di sistema](docs/images/11.diagnostic-dark.png) | ![Meteo locale](docs/images/12.weather-dark.png) |

### Display touchscreen 5" dal vivo

| Dashboard (tema chiaro) | Impostazioni rapide (tema chiaro) | Impostazioni rapide (tema scuro) |
| :---: | :---: | :---: |
| ![Dashboard su display tema chiaro](docs/images/05.dashboard-light.jpg) | ![Pannello impostazioni tema chiaro](docs/images/06.settings-light.jpg) | ![Pannello impostazioni tema scuro](docs/images/07-settings-dark.jpg) |

---

## 1. Hardware, requisiti e materiali

WallClock nasce attorno a un setup Raspberry Pi 5 con display DSI e buzzer passivo. Qui sotto trovi la distinzione tra ciò che è **necessario**, ciò che è **opzionale** e la **build di riferimento** utilizzata durante lo sviluppo.

### Requisiti minimi (obbligatori)

| Componente | Specifica minima | Note |
|---|---|---|
| **Single Board Computer** | Raspberry Pi 5 (4 GB o 8 GB RAM) | 4 GB sono ampiamente sufficienti (l'intera dashboard + Chromium kiosk utilizza < 1 GB di RAM) |
| **Archiviazione** | microSD ≥ 16 GB (consigliata 32 GB) | I dati in tempo reale vengono scritti in RAM (`/tmp/wallclock/`) per ridurre l'usura della microSD |
| **Alimentazione** | Alimentatore USB-C 5 V / 5 A (oppure HAT PoE+) | Qualsiasi alimentazione stabile conforme alle specifiche del Raspberry Pi 5 |
| **Display** | Touchscreen DSI 5" 800×480 con supporto `sysfs` backlight | Rilevato automaticamente in `/sys/class/backlight/*` |
| **Buzzer passivo** | Modulo passivo (es. MH-FMD) pilotato via PWM su **GPIO18** | Garantisce suoneria oraria, pattern personalizzati e avvisi anche senza speaker Bluetooth |
| **Sistema operativo** | Raspberry Pi OS Lite / Debian 13 (Trixie) arm64 | Non richiede un desktop environment completo (usa Xorg + Openbox + Chromium kiosk) |
| **Rete** | Ethernet (`eth0`) oppure Wi-Fi (`wlan0`) | Interfaccia rilevata automaticamente (`interface: "auto"`) |

### Componenti e integrazioni opzionali

| Componente | Funzione |
|---|---|
| **HAT PoE+** | Permette di alimentare il Raspberry Pi 5 e il display DSI tramite un singolo cavo Ethernet |
| **Speaker Bluetooth A2DP** | Abilita riproduzione MIDI (via FluidSynth), pattern polifonici e avvisi di qualità superiore; configurabile e associabile direttamente dalle **Impostazioni avanzate** (fallback automatico su buzzer se spento/disconnesso) |
| **Chiavetta USB esterna** | Utile per archiviare raccolte MIDI/pattern o backup locali su partizioni dedicate |
| **Uptime Kuma** | Istanza esterna raggiungibile da WallClock con una **Status Page pubblica** per visualizzare i monitor e ricevere allarmi sonori `PENDING` / `DOWN` |

### Build di riferimento dell'autore

| Componente | Modello utilizzato |
|---|---|
| Computer | Raspberry Pi 5 · 8 GB RAM |
| Sistema operativo | Debian GNU/Linux 13 (Trixie), arm64 |
| microSD | 32 GB |
| Display | Freenove FNK0078A, touchscreen DSI da 5" (800×480) |
| Alimentazione | Waveshare PoE HAT (H) |
| Buzzer passivo | Modulo MH-FMD collegato su GPIO18 |
| Storage opzionale | Chiavetta USB SanDisk USB 3.2 Gen 1 (partizioni dedicate per media, archivio e backup) |
| Audio opzionale | Speaker Bluetooth A2DP (via BlueALSA) |

### Collegamento del buzzer passivo (GPIO18)

| Filo (es. MH-FMD) | Pin Raspberry Pi 5 |
|---|---|
| Rosso (`VCC`) | Pin fisico 1 — `3,3 V` |
| Segnale (`I/O`) | Pin fisico 12 — `GPIO18` |
| Nero (`GND`) | Pin fisico 6 — `GND` |

Sul Raspberry Pi 5 il PWM su GPIO18 viene abilitato tramite PWM PIO aggiungendo in `/boot/firmware/config.txt` (gestito automaticamente da `install.sh`):

```ini
dtoverlay=pwm-pio,gpio=18
```

---

## 2. Installazione rapida

Su un **Raspberry Pi 5** con **Raspberry Pi OS / Debian 13 (Trixie)**:

```bash
git clone https://github.com/giansi80/wallclock.git
cd wallclock
sudo ./install.sh
```

Lo script `install.sh` è **idempotente** e non sovrascrive mai eventuali configurazioni esistenti (`app/settings.json` e `audio/config.json`). In dettaglio:

1. Installa le dipendenze ufficiali Debian 13 tramite APT:
   - **Core & audio:** `python3`, `python3-mido`, `curl`, `bluez`, `bluez-alsa-utils`, `libasound2-plugin-bluez`, `alsa-utils`, `fluidsynth`, `fluid-soundfont-gm`, `raspi-utils-core`
   - **Kiosk grafico:** `xserver-xorg`, `xinit`, `x11-xserver-utils`, `openbox`, `chromium`
2. Aggiunge l'utente di sistema ai gruppi hardware necessari (`video`, `gpio`, `audio`, `input`, `render`).
3. Aggiunge `dtoverlay=pwm-pio,gpio=18` in `/boot/firmware/config.txt` se assente.
4. Consente di scegliere la lingua iniziale dell'interfaccia (prompt interattivo su nuova installazione oppure tramite `--lang`, default `en`), crea le cartelle `audio/media/midi` e `audio/media/patterns` e inizializza `app/settings.json` e `audio/config.json` dai file `*.example.json`.
5. Configura la regola sudoers minima `/etc/sudoers.d/wallclock-vcgencmd` per consentire la lettura dello stato alimentazione/throttling (`vcgencmd get_throttled`).
6. Genera tutte le unità `systemd` in `/etc/systemd/system/` a partire dai template parametrici in `systemd/` (con utente, home e percorso di installazione reali), le abilita e le avvia.

### Opzioni utili di `install.sh`

```bash
sudo ./install.sh --user pi          # Specifica manualmente l'utente dei servizi
sudo ./install.sh --host 0.0.0.0     # Espone la dashboard anche sulla rete locale (solo su nuova installazione)
sudo ./install.sh --lang it          # Imposta la lingua iniziale UI (es. en, it; solo su nuova installazione)
sudo ./install.sh --no-kiosk         # Installa senza Xorg/Chromium (solo web, collector e audio)
sudo ./install.sh --no-apt           # Salta apt-get update/install
./install.sh --dry-run               # Simula l'installazione senza modificare nulla
```

> Se `dtoverlay=pwm-pio,gpio=18` viene aggiunto per la prima volta, è necessario riavviare il Raspberry Pi (`sudo reboot`) per rendere attivo il canale `/sys/class/pwm/pwmchip0/pwm0`.

---

## 3. Struttura del progetto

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

### Root del progetto e cartella `docs/`

| File | Funzione |
|---|---|
| `install.sh` | Script di installazione idempotente per Raspberry Pi 5 / Debian 13 (pacchetti APT, gruppi, PWM GPIO18, lingua iniziale, configurazioni e servizi systemd) |
| `CHANGELOG.md` | Cronologia delle release e delle modifiche principali per ciascuna versione |
| `LICENSE` | Testo completo della licenza open source Apache License 2.0 |
| `NOTICE` | Avviso di attribuzione autore previsto dalla sezione 4(d) di Apache License 2.0 |
| `README.md` / `README.it.md` | Documentazione principale del progetto (Inglese / Italiano) |
| `docs/PATTERNS.md` / `docs/PATTERNS.it.md` | Guida completa e specifica del linguaggio testuale `.txt` per comporre e validare pattern sonori (Inglese / Italiano) |
| `docs/images/` | Galleria fotografica dell'hardware, cablaggio GPIO del buzzer passivo, foto dal display e screenshot dell'interfaccia web |

### Cartella `app/`

| File | Funzione |
|---|---|
| `server.py` | Server HTTP locale, template engine, bootstrap sincrono i18n, cache-busting automatico CSS/JS, proxy `/api/brightness` e instradamento API |
| `collector.py` | Raccolta periodica dei dati di sistema, rete, storage, diagnostica, meteo e Uptime Kuma in `/tmp/wallclock/data.json` |
| `brightness.py` | Servizio locale dedicato al controllo della luminosità del display DSI (porta `8081`) |
| `i18n.py` / `i18n.js` / `i18n/*.json` | Motore leggero di localizzazione in Python puro + JS vanilla con rilevamento automatico dei dizionari in `app/i18n/` e fallback sull'inglese |
| `hardware_utils.py` | Rilevamento automatico e risoluzione configurabile di backlight display, interfaccia di rete e mountpoint storage |
| `kuma_utils.py` | Validazione dell'URL pubblico della Status Page di Uptime Kuma, derivazione automatica degli endpoint API e calcolo del polling adattivo |
| `weather_utils.py` | Ricerca località e previsioni Meteo locale via Open-Meteo (senza API key) più calcolo astronomico offline Alba–Tramonto |
| `alarms_api.py` | Gestione sveglie persistenti (`settings.json`), timer e snooze in RAM (`/tmp/wallclock/alarms-state.json`) e API HTTP |
| `bluetooth_api.py` | API Bluetooth: stato adattatore/speaker, scansione, associazione (`pair`/`trust`/`connect`), disconnessione, rimozione e selezione |
| `sounds_api.py` | API per impostazioni audio di base, suoni predefiniti, eccezioni per singola ora e prove sonore |
| `midi_api.py` | API per navigazione cartelle, caricamento, eliminazione e riproduzione dei file MIDI |
| `patterns_api.py` | API per elenco, editor, validazione live, caricamento, eliminazione e riproduzione dei pattern `.txt` |
| `settings.example.json` | Template di configurazione iniziale pulito (lingua default `en`, copiato in `settings.json` da `install.sh`) |
| `settings.json` | Configurazione locale persistente dell'applicazione (esclusa da Git) |
| `header-status.js` | Script comune caricato su tutte le pagine: indicatore riproduzione MIDI, sincronizzazione tema (incluso Automatico Alba–Tramonto), salvaschermo HTML5 a orario fluttuante, overlay globale STOP/SNOOZE per sveglie/timer, overlay globale ACKNOWLEDGE per allarmi Uptime Kuma `DOWN` e nascondimento cursore/scrollbar dopo 30 s di inattività |
| `*.html`, `*.css`, `*.js`, `templates/*` | Pagine in HTML, CSS e JS vanilla (`dashboard`, `diagnostics`, `monitoring`, `weather`, `alarms`, `midi`, `patterns`, `settings`) senza alcun build step |

### Cartelle `audio/`, `scripts/` e `systemd/`

| Percorso | Funzione |
|---|---|
| `audio/audio.py` | Motore audio per suoneria oraria e avvisi, con selezione automatica tra speaker Bluetooth (BlueALSA) e buzzer PWM GPIO18 |
| `audio/events.py` | Scheduler della suoneria oraria, trigger di sveglie/timer/snooze (con auto-stop di sicurezza a 5 min) e rilevamento allarmi Uptime Kuma |
| `audio/manager.py` / `manager_client.py` | Gestore audio centrale su socket Unix: coordina le riproduzioni e applica le priorità tra allarmi, suoneria, pattern e MIDI |
| `audio/midi_player.py` | Riproduzione dei file MIDI tramite FluidSynth esclusivamente sullo speaker Bluetooth A2DP |
| `audio/pattern_parser.py` / `pattern_player.py` | Parser, validatore e motore di riproduzione dei pattern `.txt` su buzzer PWM GPIO18 o speaker Bluetooth |
| `audio/patterns.py` | Definizione delle sequenze sonore base predefinite (`hourly`, `pending`, `down`, `alarm`, `timer`) distinte per Bluetooth e buzzer |
| `audio/config.example.json` / `config.json` | Template e configurazione audio locale persistente (esclusa da Git) |
| `scripts/kiosk.sh` / `backlight.sh` | Avvio di Openbox + Chromium in modalità kiosk e controllo manuale/programmato della retroilluminazione DSI |
| `systemd/*.template` | Template parametrici delle unità e dei timer `systemd` applicativi (`{{USER}}`, `{{GROUP}}`, `{{HOME}}`, `{{INSTALL_DIR}}`) |

---

## 4. Funzionalità dell'interfaccia web

### Dashboard (`/dashboard.html`)
Progettata per il display 800×480 senza scorrimento:
- Orologio con secondi (dimensione piccolo / medio / grande) e data localizzata nella lingua attiva.
- Badge discreti cliccabili per Meteo, Alba/Tramonto e Timer/prossima Sveglia.
- Temperatura CPU, carico medio a 1 minuto e percentuale RAM utilizzata.
- Indicatore stato rete nell'header (`RETE` / `NETWORK` con LED di stato online/offline).
- Pannello laterale rapido per luminosità, dimensione orologio, tema (scuro, chiaro o automatico Alba–Tramonto), **selezione lingua interfaccia**, programmazione display e accesso rapido a **Meteo locale**, **Sveglie e Timer** e **Impostazioni avanzate** (aperte in modale sopra la dashboard).

### Diagnostica (`/diagnostics.html`)
Panoramica scorrevole dello stato del Raspberry Pi: hardware, sistema operativo, rete, archiviazione, repository APT e servizi `wallclock-*`.

### Monitoraggio Uptime Kuma (`/monitoring.html` — facoltativo)
Visualizza i monitor di una **Status Page pubblica** di Uptime Kuma (stato, ping, uptime 24h) con derivazione automatica degli endpoint API. In modalità *Automatica* (predefinita) rileva l'intervallo `autoRefreshInterval` della Status Page (limiti `15–60 s`, con preset manuali opzionali `15 / 30 / 60 s`), separa il caricamento della configurazione (ogni 5 minuti con `ETag`) dagli heartbeat e accelera automaticamente il polling a `max(10, T // 2)` secondi in caso di monitor `PENDING` o `DOWN`. Quando un monitor va `DOWN`, un overlay touch full-screen risveglia il salvaschermo mostrando i servizi offline con il pulsante **ACKNOWLEDGE**, che silenzia subito i richiami ogni 30 s per quei singoli monitor (sincronizzato in RAM in `/tmp/wallclock/kuma-ack.json`, azzerato automaticamente al rientro `UP`) e apre `/monitoring.html`. Se disabilitato o non configurato, non effettua alcuna chiamata esterna.

### Meteo locale (`/weather.html` — facoltativo)
Utilizza **Open-Meteo** (gratuito, senza API key né registrazione): condizioni attuali, temperatura percepita, min/max, alba/tramonto, prossime 12 ore e prossimi 5 giorni, più **Tema automatico Alba–Tramonto** offline.

### Sveglie e Timer (`/alarms.html`)
Timer rapidi e personalizzati in RAM, sveglie settimanali persistenti con Snooze, scelta suoni (base, Pattern `.txt` o MIDI con fallback automatico su buzzer GPIO18), precedenza sulla suoneria oraria, overlay touch globale **STOP / SNOOZE** e auto-stop di sicurezza dopo 5 minuti.

### MIDI (`/midi.html`) e Patterns (`/patterns.html`)
- **MIDI:** navigazione cartelle, caricamento, eliminazione e riproduzione su speaker Bluetooth A2DP tramite FluidSynth.
- **Patterns:** editor touch-friendly con verifica live e riproduzione su **BUZZER** (GPIO18) o **BT** (con **Loop continuo**). Per la specifica completa del linguaggio consulta **[Guida al linguaggio dei Pattern sonori (`docs/PATTERNS.it.md`)](docs/PATTERNS.it.md)**.

### Impostazioni avanzate (`/settings.html`)
- **Display e interfaccia:** luminosità, dimensione orologio, tema (**Scuro**, **Chiaro**, **Automatico Alba–Tramonto**), **lingua interfaccia** (`English`, `Italiano` o qualsiasi dizionario aggiunto in `app/i18n/`) e programmazione display.
- **Salvaschermo HTML5 (facoltativo)**, **Meteo locale**, **Uptime Kuma**, **Audio generale e volumi**, **Speaker Bluetooth (scansione + pairing)** e **Suoni predefiniti / Eccezioni 24 ore**.

---

## 5. Estendere la localizzazione (`app/i18n/`)

WallClock supporta nativamente l'interfaccia multilingua (`en` e `it`) e può essere esteso a nuove lingue **senza modificare il codice**:

1. Copia [app/i18n/en.json](app/i18n/en.json) in `app/i18n/<codice>.json` (es. `de.json`, `fr.json`, `es.json`).
2. Aggiorna la sezione `_meta` (`code`, `name`, `native_name`, `locale`) e traduci i valori.
3. La nuova lingua viene **rilevata automaticamente** da `app/i18n.py`, compare subito nei selettori lingua (pannello rapido Dashboard e Impostazioni avanzate) e in `install.sh`, e le eventuali chiavi mancanti ricadono automaticamente sull'inglese.

---

## 6. Architettura, servizi e priorità audio

### Servizi `systemd`

| Unità | Funzione |
|---|---|
| `wallclock-web.service` | Server HTTP locale e API della dashboard (porta `8080`) |
| `wallclock-collector.service` | Raccolta dati di sistema, rete, storage, meteo e Uptime Kuma in `/tmp/wallclock/data.json` (RAM) |
| `wallclock-brightness.service` | Servizio dedicato alla luminosità display (porta `8081`, `SupplementaryGroups=video`) |
| `wallclock-pwm-init.service` | Inizializzazione del canale PWM0 (`/sys/class/pwm/pwmchip0/pwm0`) su GPIO18 |
| `wallclock-audio-manager.service` | Gestore audio centrale su socket Unix `/run/wallclock-audio/manager.sock` |
| `wallclock-audio.service` | Scheduler segnale orario, trigger sveglie/timer e rilevamento allarmi Uptime Kuma |
| `wallclock-kiosk.service` | Avvio Xorg, Openbox e Chromium a schermo intero su `tty1` |
| `wallclock-display-schedule.service` | Applicazione iniziale della programmazione retroilluminazione al boot |
| `wallclock-display-check.timer` | Timer periodico (ogni 30 s) che esegue `wallclock-display-check.service` |
| `wallclock-display-on.service` / `off.service` | Accensione / spegnimento manuale retroilluminazione (`backlight.sh on|off`) |

### Priorità e fallback del sottosistema audio
1. **Allarmi Uptime Kuma (`DOWN` / `PENDING`):** priorità assoluta; interrompono qualsiasi altra riproduzione. Con almeno un monitor `DOWN` non riconosciuto, l'allarme si ripete ogni 30 s fino all'**ACKNOWLEDGE** o al rientro.
2. **Sveglie e Timer:** interrompono suoneria oraria, MIDI e pattern manuali; si ripetono fino a **STOP** / **SNOOZE** con limite automatico di sicurezza di `5 minuti`.
3. **Suoneria oraria:** rispetta la fascia di accensione del display; interrompe eventuali MIDI o pattern in corso.
4. **Riproduzione manuale MIDI / Pattern:** avviabile in assenza di allarmi, sveglie o timer attivi.

---

## 7. Configurazione e API HTTP (`http://127.0.0.1:8080`)

Entrambi i file `app/settings.json` e `audio/config.json` vengono salvati in modo atomico dalle API e riletti dinamicamente dai servizi senza necessità di riavvio.

| Area | Metodo | Endpoint | Descrizione |
|---|---|---|---|
| **Dati** | `GET` | `/data.json` | Snapshot JSON in tempo reale generato in RAM dal collector |
| **Luminosità** | `GET` / `POST` | `/api/brightness` | Proxy verso `wallclock-brightness` |
| **Display** | `GET` / `POST` | `/api/display-settings` | Modalità `always` / `schedule` e orari |
| **Lingua** | `GET` / `POST` | `/api/language-settings` | Lingua attiva, elenco dizionari disponibili in `app/i18n/` e bundle live |
| **Salvaschermo** | `GET` / `POST` | `/api/screensaver-settings` | Abilitazione, timeout inattività (`1–120 min`) e opzioni |
| **Tema** | `GET` / `POST` | `/api/theme-settings` | Modalità tema (`dark`, `light`, `auto` Alba–Tramonto) e tema effettivo calcolato |
| **Meteo** | `GET` / `POST` | `/api/weather/settings`, `/api/weather/search` | Configurazione Meteo locale e ricerca località via Open-Meteo |
| **Sveglie & Timer** | `GET` / `POST` | `/api/alarms/status`, `/api/alarms/{save,toggle,delete,dismiss,snooze,cancel-snooze,test}`, `/api/timers/{start,pause,resume,cancel}` | Gestione sveglie, timer, snooze, prova suoni e arresto suoneria |
| **Uptime Kuma** | `GET` / `POST` | `/api/uptime-kuma-settings`, `/api/uptime-kuma/alerts`, `/api/uptime-kuma/acknowledge` | Abilitazione/disabilitazione, URL Status Page pubblica, polling adattivo e Acknowledge per singolo monitor `DOWN` |
| **Audio base** | `GET` / `POST` | `/api/audio/settings` | Abilitazione audio/eventi, modalità uscita (`bluetooth`/`buzzer`), volume e guadagno MIDI |
| **Bluetooth** | `GET` / `POST` | `/api/bluetooth/{status,scan,pair,select,connect,disconnect,remove}` | Stato adattatore/speaker, scansione, pairing (`NoInputNoOutput`) e selezione |
| **Suoni** | `GET` / `POST` | `/api/sounds/{settings,test,stop}` | Suoni predefiniti, eccezioni orarie, prova e arresto |
| **MIDI** | `GET` / `POST` | `/api/midi`, `/api/midi/{status,availability,folder,delete,delete-folder,upload,play,stop}` | Gestione raccolta MIDI e riproduzione Bluetooth |
| **Patterns** | `GET` / `POST` | `/api/patterns`, `/api/patterns/{content,status,availability,validate,save,upload,delete,play,stop}` | Gestione, validazione live e riproduzione pattern `.txt` |

---

## 8. Manutenzione e diagnostica rapida

Verificare lo stato dei servizi:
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

Consultare i log:
```bash
journalctl -u wallclock-web.service -u wallclock-collector.service -n 50 --no-pager
journalctl -u wallclock-pwm-init.service -u wallclock-audio-manager.service -u wallclock-audio.service -n 50 --no-pager
```

Testare manualmente i suoni base o la retroilluminazione:
```bash
python3 audio/audio.py hourly
sudo ./scripts/backlight.sh on
sudo ./scripts/backlight.sh off
sudo ./scripts/backlight.sh auto
```

---

## 9. Roadmap futura

Tra gli sviluppi e le estensioni facoltative previste per le prossime versioni:
- **Case dedicato da stampare in 3D:** è in fase di progettazione un involucro su misura per ospitare il display DSI da 5", il Raspberry Pi 5 (con eventuale HAT PoE+) e il buzzer passivo; i relativi modelli 3D pronti per la stampa (in formato `.stl` / `.3mf`, ed eventualmente `.step` per personalizzazioni) saranno pubblicati in seguito in questo repository.
- **Sensori ambientali GPIO / I2C** (es. BME280, SHT31, AHT20) per visualizzare temperatura e umidità ambiente su Dashboard e Diagnostica.
- **Attenuazione notturna automatica** della luminosità display.

---

## 10. Autore e Licenza

- **Autore:** Gianluca Francesco Signorotto
- **Sito web:** [https://www.eritrium.org](https://www.eritrium.org)
- **Contatto:** info@eritrium.org

Copyright © 2026–2027 Gianluca Francesco Signorotto.

Questo progetto è distribuito sotto **Apache License, Version 2.0**. Consulta i file [LICENSE](LICENSE) e [NOTICE](NOTICE) per i dettagli completi.
