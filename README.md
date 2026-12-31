# WallClock

Dashboard e orologio da parete/scrivania locale per **Raspberry Pi 5**, progettata per funzionare in modalità kiosk su display touchscreen DSI da 5" (800×480) con **Python puro** (zero framework web esterni) e HTML/CSS/JavaScript vanilla.

WallClock integra orologio, telemetria e diagnostica del Raspberry Pi, gestione della retroilluminazione a fasce orarie, suoneria oraria e pattern sonori personalizzati su **buzzer passivo GPIO18**, più moduli **facoltativi** configurabili interamente da interfaccia web: **speaker Bluetooth A2DP** (con scansione e pairing da UI e riproduzione file MIDI) e **monitoraggio Uptime Kuma** con allarmi sonori.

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
4. Crea le cartelle `audio/media/midi` e `audio/media/patterns` e inizializza `app/settings.json` e `audio/config.json` dai file `*.example.json`.
5. Configura la regola sudoers minima `/etc/sudoers.d/wallclock-vcgencmd` per consentire la lettura dello stato alimentazione/throttling (`vcgencmd get_throttled`).
6. Genera tutte le unità `systemd` in `/etc/systemd/system/` a partire dai template parametrici in `systemd/` (con utente, home e percorso di installazione reali), le abilita e le avvia.

### Opzioni utili di `install.sh`

```bash
sudo ./install.sh --user pi          # Specifica manualmente l'utente dei servizi
sudo ./install.sh --host 0.0.0.0     # Espone la dashboard anche sulla rete locale (solo su nuova installazione)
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
├── LICENSE
├── NOTICE
├── README.md
│
├── docs/
│   ├── PATTERNS.md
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
│   ├── dashboard.html
│   ├── style.css
│   ├── script.js
│   ├── diagnostics.html
│   ├── diagnostics.css
│   ├── diagnostics.js
│   ├── monitoring.html
│   ├── monitoring.css
│   ├── monitoring.js
│   ├── weather.html
│   ├── weather.css
│   ├── weather.js
│   ├── alarms.html
│   ├── alarms.css
│   ├── alarms.js
│   ├── midi.html
│   ├── midi.css
│   ├── midi.js
│   ├── patterns.html
│   ├── patterns.css
│   ├── patterns.js
│   ├── settings.html
│   ├── settings.css
│   ├── settings.js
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
| `install.sh` | Script di installazione idempotente per Raspberry Pi 5 / Debian 13 (pacchetti APT, gruppi, PWM GPIO18, configurazioni e servizi systemd) |
| `LICENSE` | Testo completo della licenza open source Apache License 2.0 |
| `NOTICE` | Avviso di attribuzione autore previsto dalla sezione 4(d) di Apache License 2.0 |
| `README.md` | Documentazione principale del progetto |
| `docs/PATTERNS.md` | Guida completa e specifica del linguaggio testuale `.txt` per comporre e validare pattern sonori |
| `docs/images/` | Galleria fotografica dell'hardware, cablaggio GPIO del buzzer passivo, foto dal display e screenshot dell'interfaccia web |

### Cartella `app/`

| File | Funzione |
|---|---|
| `server.py` | Server HTTP locale, template engine, cache-busting automatico CSS/JS, proxy `/api/brightness` e instradamento API |
| `collector.py` | Raccolta periodica dei dati di sistema, rete, storage, diagnostica e Uptime Kuma in `/tmp/wallclock/data.json` |
| `brightness.py` | Servizio locale dedicato al controllo della luminosità del display DSI (porta `8081`) |
| `hardware_utils.py` | Rilevamento automatico e risoluzione configurabile di backlight display, interfaccia di rete e mountpoint storage |
| `kuma_utils.py` | Validazione dell'URL pubblico della Status Page di Uptime Kuma e derivazione automatica degli endpoint API |
| `weather_utils.py` | Ricerca località e previsioni Meteo locale via Open-Meteo (senza API key) più calcolo astronomico offline Alba–Tramonto |
| `alarms_api.py` | Gestione sveglie persistenti (`settings.json`), timer e snooze in RAM (`/tmp/wallclock/alarms-state.json`) e API HTTP |
| `bluetooth_api.py` | API Bluetooth: stato adattatore/speaker, scansione, associazione (`pair`/`trust`/`connect`), disconnessione, rimozione e selezione |
| `sounds_api.py` | API per impostazioni audio di base, suoni predefiniti, eccezioni per singola ora e prove sonore |
| `midi_api.py` | API per navigazione cartelle, caricamento, eliminazione e riproduzione dei file MIDI |
| `patterns_api.py` | API per elenco, editor, validazione live, caricamento, eliminazione e riproduzione dei pattern `.txt` |
| `settings.example.json` | Template di configurazione iniziale pulito (copiato in `settings.json` da `install.sh`) |
| `settings.json` | Configurazione locale persistente dell'applicazione (esclusa da Git) |
| `dashboard.html` | Struttura HTML della schermata principale Dashboard |
| `style.css` | Stili grafici comuni e della Dashboard (tema scuro/chiaro) |
| `script.js` | Orologio, telemetria, pannello laterale impostazioni e modale Impostazioni avanzate |
| `diagnostics.html` | Struttura HTML della pagina Diagnostica |
| `diagnostics.css` | Stili grafici della pagina Diagnostica |
| `diagnostics.js` | Aggiornamento automatico dei dati hardware, storage, APT e servizi systemd |
| `monitoring.html` | Struttura HTML della pagina Monitoraggio Uptime Kuma |
| `monitoring.css` | Stili grafici della pagina Monitoraggio e della guida di configurazione |
| `monitoring.js` | Visualizzazione dei monitor Uptime Kuma oppure istruzioni quando disabilitato/non configurato |
| `weather.html` | Struttura HTML della pagina Meteo locale |
| `weather.css` | Stili grafici della pagina Meteo locale e della guida di configurazione |
| `weather.js` | Visualizzazione meteo attuale, prossime 12 ore, prossimi 5 giorni e alba/tramonto |
| `alarms.html` | Struttura HTML della pagina Sveglie e Timer |
| `alarms.css` | Stili grafici della pagina Sveglie e Timer |
| `alarms.js` | Gestione timer rapidi/personalizzati, sveglie settimanali, snooze e scelta suoni |
| `midi.html` | Struttura HTML della pagina di gestione dei file MIDI |
| `midi.css` | Stili grafici della pagina MIDI |
| `midi.js` | Navigazione cartelle, caricamento, eliminazione e riproduzione MIDI |
| `patterns.html` | Struttura HTML della pagina di gestione ed editor dei pattern `.txt` |
| `patterns.css` | Stili grafici della pagina Patterns |
| `patterns.js` | Elenco, editor modale con verifica live, caricamento, eliminazione e riproduzione su buzzer/Bluetooth |
| `settings.html` | Struttura HTML della pagina Impostazioni avanzate (apribile anche in modale `?embed=1`) |
| `settings.css` | Stili grafici della pagina Impostazioni avanzate |
| `settings.js` | Gestione display, Uptime Kuma, audio generale, pairing Bluetooth, suoni predefiniti e mappa 24 ore |
| `header-status.js` | Script comune caricato su tutte le pagine: indicatore riproduzione MIDI, sincronizzazione tema (incluso Automatico Alba–Tramonto), salvaschermo HTML5 a orario fluttuante, overlay globale STOP/SNOOZE per sveglie/timer e nascondimento cursore/scrollbar dopo 30 s di inattività |
| `templates/header.html` | Intestazione comune con stato rete, indicatore MIDI, timestamp e segnaposto azioni |
| `templates/footer.html` | Piè di pagina comune alle pagine |
| `templates/*-actions.html` | Pulsanti di navigazione e azioni specifiche di ciascuna pagina (`dashboard`, `diagnostics`, `monitoring`, `weather`, `alarms`, `midi`, `patterns`, `settings`) |

La separazione tra HTML, CSS e JavaScript vanilla consente di modificare struttura, aspetto grafico e logica client in modo indipendente senza build step.

### Cartella `audio/`

| File | Funzione |
|---|---|
| `audio.py` | Motore audio per suoneria oraria e avvisi, con selezione automatica tra speaker Bluetooth (BlueALSA) e buzzer PWM GPIO18 |
| `events.py` | Scheduler della suoneria oraria, trigger di sveglie/timer/snooze (con auto-stop di sicurezza a 5 min) e rilevamento allarmi Uptime Kuma |
| `manager.py` | Gestore audio centrale su socket Unix: coordina le riproduzioni e applica le priorità tra allarmi, suoneria, pattern e MIDI |
| `manager_client.py` | Client IPC utilizzato dagli altri moduli per comunicare con `manager.py` |
| `midi_player.py` | Riproduzione dei file MIDI tramite FluidSynth esclusivamente sullo speaker Bluetooth A2DP |
| `pattern_parser.py` | Parser e validatore del linguaggio dei pattern testuali `.txt` (metadati, note EN/IT, frequenze Hz, accordi, `SWEEP`, `TRILL`, `REST`) |
| `pattern_player.py` | Motore di riproduzione dei pattern `.txt` su buzzer PWM GPIO18 o speaker Bluetooth (WAV temporaneo in `/tmp/wallclock/audio/`) |
| `patterns.py` | Definizione delle sequenze sonore base predefinite (`hourly`, `pending`, `down`, `alarm`, `timer`) distinte per Bluetooth e buzzer |
| `config.example.json` | Template di configurazione audio iniziale pulito (copiato in `config.json` da `install.sh`) |
| `config.json` | Configurazione audio locale persistente: abilitazioni, modalità uscita, MAC Bluetooth, volumi, suoni predefiniti ed eccezioni orarie (esclusa da Git) |

### Cartella `scripts/`

| File | Funzione |
|---|---|
| `kiosk.sh` | Avvio di Openbox e Chromium in modalità kiosk a schermo intero |
| `backlight.sh` | Gestione manuale (`on`/`off`) e automatica (`auto`) della retroilluminazione del display DSI tramite `settings.json` |

### Cartella `systemd/`

| File | Funzione |
|---|---|
| `*.service.template` | Template parametrici delle unità `systemd` applicative (`{{USER}}`, `{{GROUP}}`, `{{HOME}}`, `{{INSTALL_DIR}}`) installati da `install.sh` |
| `wallclock-display-check.timer.template` | Template del timer periodico (ogni 30 s) per la verifica della fascia oraria di accensione/spegnimento del display |

---

## 4. Funzionalità dell'interfaccia web

### Dashboard (`/dashboard.html`)
Progettata per il display 800×480 senza scorrimento:
- Orologio con secondi (dimensione piccolo / medio / grande) e data in italiano.
- Badge discreti cliccabili per Meteo, Alba/Tramonto e Timer/prossima Sveglia (senza aggiungere nuove icone all'header).
- Temperatura CPU, carico medio a 1 minuto e percentuale RAM utilizzata.
- Indicatore stato rete nell'header (`ETHERNET ONLINE` / `WI-FI ONLINE` / `RETE ASSENTE`).
- Pannello laterale rapido per luminosità, dimensione orologio, tema (scuro, chiaro o automatico Alba–Tramonto), programmazione display e accesso rapido a **Meteo locale**, **Sveglie e Timer** e **Impostazioni avanzate** (aperte in modale sopra la dashboard).

### Diagnostica (`/diagnostics.html`)
Panoramica scorrevole dello stato del Raspberry Pi:
- **Hardware:** modello, hostname, architettura, temperatura, frequenza CPU, RAM, carico 1/5/15 min e stato throttling/sottotensione (`vcgencmd`).
- **Sistema operativo e rete:** distribuzione, kernel, versione Python, uptime, stato riavvio richiesto (`/run/reboot-required`), interfaccia, velocità, MAC, gateway e indirizzi IPv4/IPv6.
- **Archiviazione:** spazio utilizzato/disponibile di `/` e degli eventuali mountpoint configurati o rilevati automaticamente.
- **Repository APT:** elenco dei repository abilitati (`.sources` e `.list`).
- **Servizi WallClock:** rilevamento automatico di tutte le unità `systemd` con prefisso `wallclock-*` (servizi e timer).

### Monitoraggio Uptime Kuma (`/monitoring.html` — facoltativo)
Completamente indipendente dal funzionamento base di WallClock:
- Se **abilitato e configurato** nelle Impostazioni avanzate tramite l'URL di una **Status Page pubblica** (es. `https://monitoring.esempio.it/status/general`), WallClock ricava automaticamente gli endpoint `/api/status-page/<slug>` e `/api/status-page/heartbeat/<slug>` e mostra tutti i monitor (stato, ping, uptime 24h).
- Se **disabilitato o non configurato**, il collector non effettua alcuna chiamata esterna e la pagina mostra una guida essenziale passo-passo con collegamento diretto alle Impostazioni avanzate.

### Meteo locale (`/weather.html` — facoltativo)
Utilizza **Open-Meteo** (gratuito, senza API key né registrazione) ed è completamente disattivabile:
- Configurabile dalle Impostazioni avanzate cercando semplicemente il nome della città (es. `Milano` → `Italia · Milano (Lombardia)`).
- Mostra condizioni attuali, temperatura e percepita, min/max, **alba e tramonto**, umidità, vento, pressione, precipitazioni, previsione **prossime 12 ore** e **prossimi 5 giorni**.
- Quando attivo, sulla Dashboard compare un badge discreto e cliccabile con icona e temperatura esterna (senza aggiungere nuove icone all'header).
- La stessa località abilita il **Tema automatico Alba–Tramonto** (calcolato anche offline tramite algoritmo solare NOAA), che alterna automaticamente tema chiaro di giorno e tema scuro di notte su tutte le pagine.

### Sveglie e Timer (`/alarms.html`)
Accessibili dal pannello laterale **Impostazioni** o dal badge discreto in Dashboard (quando è attivo un timer o una sveglia):
- **Timer rapidi e personalizzati:** avvio in un tocco (`1`, `3`, `5`, `10`, `15`, `30 min`) o durata `h:m:s`, etichetta, pausa/ripresa/annullamento; stato gestito in RAM (`/tmp/wallclock/alarms-state.json`) e sincronizzato tra touchscreen e browser in LAN.
- **Sveglie programmate:** salvate in `app/settings.json` con orario `HH:MM`, etichetta, ripetizione (*Una volta*, giorni singoli `Lun–Dom`, *Lun–Ven*, *Weekend*, *Tutti i giorni*) e durata Snooze (`1–30 min`).
- **Suoni e fallback sicuro:** per ciascuna sveglia o timer si può scegliere il suono base dedicato (`alarm` / `timer` in `audio/patterns.py`), qualsiasi **Pattern `.txt`** o qualsiasi **MIDI** (se lo speaker Bluetooth è spento/disconnesso, i MIDI passano automaticamente al suono base `alarm`/`timer` sul buzzer GPIO18).
- **Precedenza e sicurezza:** suonano sempre (anche con display spento), hanno precedenza sulla suoneria oraria (es. sveglia alle `07:00`), risvegliano automaticamente il Salvaschermo mostrando un overlay touch **STOP / SNOOZE** su tutte le pagine e si spengono automaticamente dopo **5 minuti** di sicurezza.

### MIDI (`/midi.html`)
Gestione e riproduzione dei file `.mid` / `.midi` salvati in `audio/media/midi/` (max 20 MiB per file):
- Navigazione cartelle, creazione/eliminazione cartelle vuote, caricamento multiplo, eliminazione con conferma, Play/Stop.
- Riproduzione tramite **FluidSynth** esclusivamente su speaker Bluetooth A2DP (il buzzer non viene mai usato per i MIDI).

### Patterns (`/patterns.html`)
Gestione, editor touch-friendly e riproduzione di sequenze sonore personalizzate in formato testuale `.txt` salvate in `audio/media/patterns/`:
- Riproduzione esplicita su **BUZZER** (PWM GPIO18) o **BT** (speaker Bluetooth) con opzione **Loop continuo** (limite di sicurezza `10 min`) e **STOP**.
- **Linguaggio dedicato `.txt`:** i pattern usano un formato dichiarativo autonomo (validato da `audio/pattern_parser.py`) con metadati (`name`, `description`, `bpm`, `repeat`), note musicali in notazione inglese o italiana (`C4`, `Fa#5`, `Sib4`), frequenze esplicite (`200–5000 Hz`), durate in `ms` o frazioni musicali, accordi (`+`), glissati (`SWEEP`), trilli (`TRILL`) e pause (`REST`), utilizzabili anche come suonerie orarie o allarmi nelle Impostazioni avanzate.
- Per la specifica completa del linguaggio, i limiti hardware del buzzer, gli esempi pronti da copiare e la validazione da terminale, consulta la guida dedicata: **[Guida al linguaggio dei Pattern sonori (`docs/PATTERNS.md`)](docs/PATTERNS.md)**.

### Impostazioni avanzate (`/settings.html`)
Accessibili in modale dalla Dashboard o direttamente come pagina autonoma:
- **Display e interfaccia:** luminosità (tramite proxy `/api/brightness`, funzionante anche da LAN), dimensione orologio, tema (**Scuro**, **Chiaro**, **Automatico Alba–Tramonto**) e programmazione accensione/spegnimento (24h o fascia oraria, inclusi intervalli a cavallo della mezzanotte).
- **Salvaschermo HTML5 (facoltativo):** schermo nero full-screen attivato dopo il tempo di inattività scelto (`1–30 min`), con orario che fluttua dolcemente tramite CSS `translate3d` (consumo CPU quasi nullo), opzioni per secondi, data e meteo, pulsante **Prova ora**, risveglio al primo tocco (assorbito per evitare click involontari) e risveglio automatico su allarme Uptime Kuma `DOWN`.
- **Meteo locale e località (facoltativo):** ricerca località tramite Open-Meteo Geocoding, attivazione/disattivazione previsioni locali e anteprima alba/tramonto del giorno.
- **Monitoraggio Uptime Kuma (facoltativo):** attivazione/disattivazione, URL Status Page pubblica e anteprima live degli endpoint API derivati.
- **Audio generale e volumi:** attivazione/disattivazione sistema audio, segnale orario, allarmi `PENDING`/`DOWN`, modalità uscita (`Bluetooth con fallback buzzer GPIO18` oppure `Solo buzzer passivo GPIO18`), slider volume avvisi e guadagno MIDI.
- **Speaker Bluetooth (facoltativo):** stato adattatore e speaker attivo (inclusa verifica profilo A2DP BlueALSA), gestione dispositivi già associati (selezione come speaker, connessione/disconnessione, rimozione) e **scansione + pairing guidato** di nuovi speaker direttamente da interfaccia web.
- **Suoni predefiniti ed eccezioni orarie (`00:00 – 23:00`):** personalizzazione di `hourly`, `pending`, `down` e singole ore scegliendo tra suono base (`audio/patterns.py`), **Silenzioso**, pattern `.txt` o file MIDI, con pulsante **Prova** e salvataggio immediatamente attivo senza riavvii.

---

## 5. Architettura, servizi e priorità audio

### Servizi `systemd`

| Unità | Funzione |
|---|---|
| `wallclock-web.service` | Server HTTP locale e API della dashboard (porta `8080`) |
| `wallclock-collector.service` | Raccolta dati di sistema, rete, storage e Uptime Kuma in `/tmp/wallclock/data.json` (RAM) |
| `wallclock-brightness.service` | Servizio dedicato alla luminosità display (porta `8081`, `SupplementaryGroups=video`) |
| `wallclock-pwm-init.service` | Inizializzazione del canale PWM0 (`/sys/class/pwm/pwmchip0/pwm0`) su GPIO18 |
| `wallclock-audio-manager.service` | Gestore audio centrale su socket Unix `/run/wallclock-audio/manager.sock` |
| `wallclock-audio.service` | Scheduler segnale orario e rilevamento transizioni/allarmi Uptime Kuma |
| `wallclock-kiosk.service` | Avvio Xorg, Openbox e Chromium a schermo intero su `tty1` |
| `wallclock-display-schedule.service` | Applicazione iniziale della programmazione retroilluminazione al boot |
| `wallclock-display-check.timer` | Timer periodico (ogni 30 s) che esegue `wallclock-display-check.service` |
| `wallclock-display-on.service` / `off.service` | Accensione / spegnimento manuale retroilluminazione (`backlight.sh on|off`) |

### Priorità e fallback del sottosistema audio
1. **Allarmi Uptime Kuma (`DOWN` / `PENDING`):** priorità assoluta; interrompono qualsiasi altra riproduzione. In presenza di almeno un monitor `DOWN`, l'allarme viene ripetuto ogni 30 s fino al rientro.
2. **Sveglie e Timer:** interrompono suoneria oraria (anche allo scoccare dell'ora esatta), MIDI e pattern manuali; si ripetono fino a **STOP** / **SNOOZE** con limite automatico di sicurezza di `5 minuti`.
3. **Suoneria oraria:** rispetta la fascia di accensione del display; interrompe eventuali MIDI o pattern in corso.
4. **Riproduzione manuale MIDI / Pattern:** avviabile solo in assenza di allarmi, sveglie o timer attivi.
- **Fallback automatico:** se un evento (o una sveglia/timer) usa un MIDI ma lo speaker Bluetooth è spento/disconnesso (o in modalità *Solo buzzer*), viene riprodotto automaticamente il relativo suono base sul buzzer GPIO18; i pattern `.txt` negli eventi automatici passano automaticamente al buzzer.

---

## 6. Configurazione e API HTTP

### File di configurazione
- **`app/settings.json`** (da `app/settings.example.json`): configurazione di server (`host`, `port`), collector (`interface` `"auto"` o nome esplicito, `storage_mounts` `"auto"` o lista percorsi), `uptime_kuma` (`enabled`, `status_page_url`), `brightness` (`backlight_path` `"auto"` o percorso sysfs, `minimum`) e `display` (`mode`, `on_time`, `off_time`).
- **`audio/config.json`** (da `audio/config.example.json`): configurazione audio (`enabled`, `output`, `bluetooth_device`, `volume`, `midi_gain`, `hourly_chime`, `uptime_kuma_down`, `uptime_kuma_pending`, `sounds`).

Entrambi i file vengono salvati in modo atomico dalle API e riletti dinamicamente dai servizi senza necessità di riavvio.

### Riferimento API (`http://127.0.0.1:8080`)

| Area | Metodo | Endpoint | Descrizione |
|---|---|---|---|
| **Dati** | `GET` | `/data.json` | Snapshot JSON in tempo reale generato in RAM dal collector |
| **Luminosità** | `GET` / `POST` | `/api/brightness` | Proxy verso `wallclock-brightness` (lettura e impostazione luminosità) |
| **Display** | `GET` / `POST` | `/api/display-settings` | Lettura e salvataggio modalità `always` / `schedule` e orari |
| **Salvaschermo** | `GET` / `POST` | `/api/screensaver-settings` | Abilitazione, timeout inattività (`1–120 min`) e opzioni (secondi, data, meteo) |
| **Tema** | `GET` / `POST` | `/api/theme-settings` | Modalità tema (`dark`, `light`, `auto` Alba–Tramonto) e tema effettivo calcolato |
| **Meteo** | `GET` / `POST` | `/api/weather/settings`, `/api/weather/search` | Configurazione Meteo locale e ricerca località via Open-Meteo |
| **Sveglie & Timer** | `GET` / `POST` | `/api/alarms/status`, `/api/alarms/{save,toggle,delete,dismiss,snooze,cancel-snooze,test}`, `/api/timers/{start,pause,resume,cancel}` | Gestione sveglie, timer, snooze, prova suoni e arresto suoneria |
| **Uptime Kuma** | `GET` / `POST` | `/api/uptime-kuma-settings` | Abilitazione/disabilitazione e URL Status Page pubblica |
| **Audio base** | `GET` / `POST` | `/api/audio/settings` | Abilitazione audio/eventi, modalità uscita (`bluetooth`/`buzzer`), volume e guadagno MIDI |
| **Bluetooth** | `GET` | `/api/bluetooth/status` | Stato adattatore, speaker attivo e dispositivi associati (`is_audio`, `a2dp_ready`) |
| **Bluetooth** | `POST` | `/api/bluetooth/{scan,pair,select,connect,disconnect,remove}` | Scansione, pairing (`NoInputNoOutput`), connessione, disconnessione, rimozione e selezione speaker |
| **Suoni** | `GET` / `POST` | `/api/sounds/settings` | Configurazione suoni predefiniti ed eccezioni orarie |
| **Suoni** | `POST` | `/api/sounds/{test,stop}` | Prova suono o arresto riproduzione non di allarme |
| **MIDI** | `GET` / `POST` | `/api/midi`, `/api/midi/{status,availability,folder,delete,delete-folder,upload,play,stop}` | Gestione raccolta MIDI e riproduzione Bluetooth |
| **Patterns** | `GET` / `POST` | `/api/patterns`, `/api/patterns/{content,status,availability,validate,save,upload,delete,play,stop}` | Gestione, validazione live e riproduzione pattern `.txt` |

---

## 7. Manutenzione e diagnostica rapida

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

## 8. Roadmap futura

Tra gli sviluppi e le estensioni facoltative previste per le prossime versioni:
- **Case dedicato da stampare in 3D:** è in fase di progettazione un involucro su misura per ospitare il display DSI da 5", il Raspberry Pi 5 (con eventuale HAT PoE+) e il buzzer passivo; i relativi modelli 3D pronti per la stampa (in formato `.stl` / `.3mf`, ed eventualmente `.step` per personalizzazioni) saranno pubblicati in seguito in questo repository.
- **Sensori ambientali GPIO / I2C** (es. BME280, SHT31, AHT20) per visualizzare temperatura e umidità ambiente su Dashboard e Diagnostica.
- **Attenuazione notturna automatica** della luminosità display.

---

## 9. Autore e Licenza

- **Autore:** Gianluca Francesco Signorotto
- **Sito web:** [https://www.eritrium.org](https://www.eritrium.org)
- **Contatto:** info@eritrium.org

Copyright © 2026 Gianluca Francesco Signorotto.

Questo progetto è distribuito sotto **Apache License, Version 2.0**. Consulta i file [LICENSE](LICENSE) e [NOTICE](NOTICE) per i dettagli completi.
