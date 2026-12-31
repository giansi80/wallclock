#!/usr/bin/env bash
# Script di installazione idempotente per WallClock su Raspberry Pi 5
# (Raspberry Pi OS / Debian 13 Trixie arm64).
# Licenza: Apache 2.0

set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
INSTALL_DIR="$SCRIPT_DIR"

TARGET_USER=""
BIND_HOST=""
SELECTED_LANG=""
INSTALL_KIOSK=1
RUN_APT=1
DRY_RUN=0
NEEDS_REBOOT=0

# Pacchetti Debian 13 (Raspberry Pi OS) verificati
CORE_PACKAGES=(
    python3
    python3-mido
    curl
    bluez
    bluez-alsa-utils
    libasound2-plugin-bluez
    alsa-utils
    fluidsynth
    fluid-soundfont-gm
    raspi-utils-core
)

KIOSK_PACKAGES=(
    xserver-xorg
    xinit
    x11-xserver-utils
    openbox
    chromium
)

USER_GROUPS=(
    video
    gpio
    audio
    input
    render
)

usage() {
    cat <<'EOF'
Uso: sudo ./install.sh [opzioni]

Opzioni:
  --user <utente>   Utente di sistema che eseguirà i servizi WallClock
                    (default: $SUDO_USER oppure proprietario della cartella)
  --host <ip>       Indirizzo di ascolto per un nuovo app/settings.json
                    (es. 127.0.0.1 oppure 0.0.0.0; non modifica file esistenti)
  --lang <codice>   Lingua iniziale interfaccia per un nuovo app/settings.json
                    (es. en, it; default: en, oppure selezione interattiva)
  --no-kiosk        Salta l'installazione di Xorg/Chromium e wallclock-kiosk.service
  --no-apt          Salta l'installazione dei pacchetti APT
  --dry-run         Simula tutte le verifiche senza modificare il sistema
  -h, --help        Mostra questo messaggio
EOF
}

log() {
    printf '[WallClock] %s\n' "$*"
}

warn() {
    printf '[WallClock] ATTENZIONE: %s\n' "$*" >&2
}

die() {
    printf '[WallClock] ERRORE: %s\n' "$*" >&2
    exit 1
}

while [ $# -gt 0 ]; do
    case "$1" in
        --user)
            [ $# -ge 2 ] || die "L'opzione --user richiede un argomento."
            TARGET_USER="$2"
            shift 2
            ;;
        --host)
            [ $# -ge 2 ] || die "L'opzione --host richiede un argomento."
            BIND_HOST="$2"
            shift 2
            ;;
        --lang)
            [ $# -ge 2 ] || die "L'opzione --lang richiede un argomento."
            SELECTED_LANG="$(printf '%s' "$2" | tr '[:upper:]' '[:lower:]')"
            shift 2
            ;;
        --no-kiosk)
            INSTALL_KIOSK=0
            shift
            ;;
        --no-apt)
            RUN_APT=0
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            die "Opzione sconosciuta: $1 (usa --help per l'elenco)."
            ;;
    esac
done

if [ "$DRY_RUN" -eq 0 ] && [ "$(id -u)" -ne 0 ]; then
    die "Esegui questo script come root (es. sudo ./install.sh)."
fi

# Individua l'utente target non-root
if [ -z "$TARGET_USER" ]; then
    if [ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ]; then
        TARGET_USER="$SUDO_USER"
    else
        OWNER="$(stat -c '%U' "$INSTALL_DIR" 2>/dev/null || true)"
        if [ -n "$OWNER" ] && [ "$OWNER" != "root" ] && [ "$OWNER" != "UNKNOWN" ]; then
            TARGET_USER="$OWNER"
        else
            die "Impossibile rilevare automaticamente l'utente target. Specificalo con --user <utente>."
        fi
    fi
fi

id "$TARGET_USER" >/dev/null 2>&1 || die "Utente '$TARGET_USER' non trovato sul sistema."
TARGET_GROUP="$(id -gn "$TARGET_USER")"
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
[ -n "$TARGET_HOME" ] || die "Impossibile determinare la directory home di '$TARGET_USER'."

[ -d "$INSTALL_DIR/systemd" ] || die "Cartella template '$INSTALL_DIR/systemd' mancante."
[ -f "$INSTALL_DIR/app/settings.example.json" ] || die "File '$INSTALL_DIR/app/settings.example.json' mancante."
[ -f "$INSTALL_DIR/audio/config.example.json" ] || die "File '$INSTALL_DIR/audio/config.example.json' mancante."

# Rileva le lingue disponibili in app/i18n/*.json
AVAILABLE_LANGS=()
if [ -d "$INSTALL_DIR/app/i18n" ]; then
    for lang_file in "$INSTALL_DIR"/app/i18n/*.json; do
        [ -f "$lang_file" ] || continue
        AVAILABLE_LANGS+=("$(basename "$lang_file" .json)")
    done
fi
[ "${#AVAILABLE_LANGS[@]}" -gt 0 ] || AVAILABLE_LANGS=("en")

lang_is_valid() {
    local code="$1"
    for item in "${AVAILABLE_LANGS[@]}"; do
        [ "$item" = "$code" ] && return 0
    done
    return 1
}

if [ -n "$SELECTED_LANG" ]; then
    lang_is_valid "$SELECTED_LANG" || die "Lingua non supportata: '$SELECTED_LANG' (disponibili: ${AVAILABLE_LANGS[*]})."
elif [ ! -f "$INSTALL_DIR/app/settings.json" ] && [ "$DRY_RUN" -eq 0 ] && [ -t 0 ]; then
    printf '\nSelect WallClock interface language / Seleziona lingua interfaccia [%s] (default: en): ' "$(IFS=/; echo "${AVAILABLE_LANGS[*]}")"
    read -r INPUT_LANG || INPUT_LANG=""
    INPUT_LANG="$(printf '%s' "$INPUT_LANG" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
    if [ -z "$INPUT_LANG" ]; then
        SELECTED_LANG="en"
    elif lang_is_valid "$INPUT_LANG"; then
        SELECTED_LANG="$INPUT_LANG"
    else
        warn "Lingua '$INPUT_LANG' non riconosciuta: uso il default 'en'."
        SELECTED_LANG="en"
    fi
else
    SELECTED_LANG="en"
fi

log "Directory installazione : $INSTALL_DIR"
log "Utente / Gruppo servizi : $TARGET_USER:$TARGET_GROUP (home: $TARGET_HOME)"
log "Modalità Kiosk          : $([ "$INSTALL_KIOSK" -eq 1 ] && echo 'attiva' || echo 'disabilitata (--no-kiosk)')"
log "Lingua predefinita UI   : $SELECTED_LANG (solo su nuovo app/settings.json)"
[ "$DRY_RUN" -eq 1 ] && log "Modalità DRY-RUN attiva: nessuna modifica verrà applicata."

# 1. Dipendenze APT
if [ "$RUN_APT" -eq 1 ]; then
    PACKAGES=("${CORE_PACKAGES[@]}")
    if [ "$INSTALL_KIOSK" -eq 1 ]; then
        PACKAGES+=("${KIOSK_PACKAGES[@]}")
    fi

    if [ "$DRY_RUN" -eq 1 ]; then
        log "[dry-run] Installerebbe pacchetti APT: ${PACKAGES[*]}"
    else
        log "Aggiornamento indici e installazione dipendenze APT..."
        export DEBIAN_FRONTEND=noninteractive
        apt-get update
        apt-get install -y "${PACKAGES[@]}"
    fi
else
    log "Installazione pacchetti APT saltata (--no-apt)."
fi

# 2. Gruppi hardware per l'utente target
GROUPS_TO_ADD=()
for grp in "${USER_GROUPS[@]}"; do
    if getent group "$grp" >/dev/null 2>&1; then
        GROUPS_TO_ADD+=("$grp")
    else
        warn "Gruppo di sistema '$grp' non presente (saltato)."
    fi
done

if [ "${#GROUPS_TO_ADD[@]}" -gt 0 ]; then
    GROUPS_CSV="$(IFS=,; echo "${GROUPS_TO_ADD[*]}")"
    if [ "$DRY_RUN" -eq 1 ]; then
        log "[dry-run] Aggiungerebbe '$TARGET_USER' ai gruppi: $GROUPS_CSV"
    else
        log "Aggiunta utente '$TARGET_USER' ai gruppi: $GROUPS_CSV"
        usermod -aG "$GROUPS_CSV" "$TARGET_USER"
    fi
fi

# 3. Overlay PWM PIO su GPIO18 per il buzzer passivo (Raspberry Pi 5)
BOOT_CONFIG=""
if [ -f "/boot/firmware/config.txt" ]; then
    BOOT_CONFIG="/boot/firmware/config.txt"
elif [ -f "/boot/config.txt" ]; then
    BOOT_CONFIG="/boot/config.txt"
fi

if [ -n "$BOOT_CONFIG" ]; then
    if grep -Eq '^[[:space:]]*dtoverlay=pwm-pio,gpio=18([[:space:]]|$)' "$BOOT_CONFIG"; then
        log "Overlay PWM GPIO18 già configurato in $BOOT_CONFIG."
    else
        NEEDS_REBOOT=1
        if [ "$DRY_RUN" -eq 1 ]; then
            log "[dry-run] Aggiungerebbe 'dtoverlay=pwm-pio,gpio=18' in $BOOT_CONFIG (richiede riavvio)."
        else
            log "Aggiunta di 'dtoverlay=pwm-pio,gpio=18' in $BOOT_CONFIG..."
            {
                printf '\n# WallClock: PWM PIO su GPIO18 per buzzer passivo\n'
                printf 'dtoverlay=pwm-pio,gpio=18\n'
            } >> "$BOOT_CONFIG"
        fi
    fi
else
    warn "File /boot/firmware/config.txt non trovato: verifica manualmente 'dtoverlay=pwm-pio,gpio=18'."
fi

# 4. Cartelle dati e configurazioni iniziali (senza sovrascrivere file esistenti)
if [ "$DRY_RUN" -eq 1 ]; then
    log "[dry-run] Creerebbe cartelle audio/media/midi e audio/media/patterns"
    [ -f "$INSTALL_DIR/app/settings.json" ] \
        && log "[dry-run] app/settings.json esiste già (verrebbe preservato)" \
        || log "[dry-run] Creerebbe app/settings.json da app/settings.example.json"
    [ -f "$INSTALL_DIR/audio/config.json" ] \
        && log "[dry-run] audio/config.json esiste già (verrebbe preservato)" \
        || log "[dry-run] Creerebbe audio/config.json da audio/config.example.json"
else
    mkdir -p "$INSTALL_DIR/audio/media/midi" "$INSTALL_DIR/audio/media/patterns"
    chown -R "$TARGET_USER:$TARGET_GROUP" "$INSTALL_DIR/audio/media"

    chmod +x "$INSTALL_DIR/scripts/kiosk.sh" "$INSTALL_DIR/scripts/backlight.sh"

    if [ ! -f "$INSTALL_DIR/app/settings.json" ]; then
        cp "$INSTALL_DIR/app/settings.example.json" "$INSTALL_DIR/app/settings.json"
        if [ -n "$BIND_HOST" ] || [ -n "$SELECTED_LANG" ]; then
            python3 - "$INSTALL_DIR/app/settings.json" "$BIND_HOST" "$SELECTED_LANG" <<'PY'
import json, sys
from pathlib import Path
path = Path(sys.argv[1])
bind_host = sys.argv[2]
lang_code = sys.argv[3]
data = json.loads(path.read_text(encoding="utf-8"))
if bind_host:
    data.setdefault("server", {})["host"] = bind_host
if lang_code:
    data.setdefault("language", {})["code"] = lang_code
path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
PY
        fi
        chown "$TARGET_USER:$TARGET_GROUP" "$INSTALL_DIR/app/settings.json"
        log "Creato app/settings.json da template (lingua: $SELECTED_LANG)."
    else
        log "app/settings.json già presente: mantenuto invariato."
    fi

    if [ ! -f "$INSTALL_DIR/audio/config.json" ]; then
        cp "$INSTALL_DIR/audio/config.example.json" "$INSTALL_DIR/audio/config.json"
        chown "$TARGET_USER:$TARGET_GROUP" "$INSTALL_DIR/audio/config.json"
        chmod 640 "$INSTALL_DIR/audio/config.json"
        log "Creato audio/config.json da template."
    else
        log "audio/config.json già presente: mantenuto invariato."
    fi
fi

# 5. Regola sudoers minima per lettura stato alimentazione (vcgencmd get_throttled)
SUDOERS_FILE="/etc/sudoers.d/wallclock-vcgencmd"
if [ "$DRY_RUN" -eq 1 ]; then
    log "[dry-run] Creerebbe $SUDOERS_FILE per '$TARGET_USER' (/usr/bin/vcgencmd get_throttled)."
else
    TMP_SUDOERS="$(mktemp)"
    printf '%s ALL=(root) NOPASSWD: /usr/bin/vcgencmd get_throttled\n' "$TARGET_USER" > "$TMP_SUDOERS"
    chmod 440 "$TMP_SUDOERS"
    if visudo -cf "$TMP_SUDOERS" >/dev/null 2>&1; then
        mv "$TMP_SUDOERS" "$SUDOERS_FILE"
        log "Configurata regola sudoers per vcgencmd ($SUDOERS_FILE)."
    else
        rm -f "$TMP_SUDOERS"
        die "Validazione visudo fallita per $SUDOERS_FILE."
    fi
fi

# 6. Generazione unità systemd parametriche
render_unit() {
    local template="$1"
    local dest="$2"
    python3 - "$template" "$dest" "$TARGET_USER" "$TARGET_GROUP" "$TARGET_HOME" "$INSTALL_DIR" <<'PY'
import sys
from pathlib import Path
tpl_path, dest_path, user, group, home, install_dir = sys.argv[1:7]
content = Path(tpl_path).read_text(encoding="utf-8")
content = (
    content.replace("{{USER}}", user)
           .replace("{{GROUP}}", group)
           .replace("{{HOME}}", home)
           .replace("{{INSTALL_DIR}}", install_dir)
)
Path(dest_path).write_text(content, encoding="utf-8")
PY
}

UNITS_INSTALLED=0
for tpl in "$INSTALL_DIR"/systemd/*.template; do
    [ -f "$tpl" ] || continue
    unit_name="$(basename "$tpl" .template)"
    if [ "$INSTALL_KIOSK" -eq 0 ] && [ "$unit_name" = "wallclock-kiosk.service" ]; then
        log "Saltata unità $unit_name (--no-kiosk)."
        continue
    fi
    UNITS_INSTALLED=$((UNITS_INSTALLED + 1))
    if [ "$DRY_RUN" -eq 1 ]; then
        log "[dry-run] Genererebbe /etc/systemd/system/$unit_name"
    else
        render_unit "$tpl" "/etc/systemd/system/$unit_name"
        chmod 644 "/etc/systemd/system/$unit_name"
    fi
done
log "Unità systemd elaborate: $UNITS_INSTALLED"

# 7. Abilitazione e avvio servizi systemd
ENABLE_UNITS=(
    wallclock-collector.service
    wallclock-web.service
    wallclock-brightness.service
    wallclock-audio-manager.service
    wallclock-audio.service
    wallclock-display-schedule.service
    wallclock-display-check.timer
)

if [ "$INSTALL_KIOSK" -eq 1 ]; then
    ENABLE_UNITS+=(wallclock-kiosk.service)
fi

if [ "$DRY_RUN" -eq 1 ]; then
    log "[dry-run] Eseguirebbe systemctl daemon-reload e abiliterebbe: ${ENABLE_UNITS[*]}"
else
    systemctl daemon-reload

    for sys_svc in bluetooth.service bluealsa.service; do
        if systemctl list-unit-files "$sys_svc" --no-legend 2>/dev/null | grep -q "$sys_svc"; then
            systemctl enable --now "$sys_svc" || warn "Impossibile avviare $sys_svc"
        fi
    done

    for unit in "${ENABLE_UNITS[@]}"; do
        systemctl enable "$unit"
    done

    # Avvia subito i servizi applicativi (se non serve riavvio per il PWM, avvia tutto)
    for unit in wallclock-collector.service wallclock-web.service wallclock-brightness.service wallclock-display-check.timer; do
        systemctl restart "$unit" || warn "Avvio di $unit non riuscito"
    done

    if [ "$NEEDS_REBOOT" -eq 0 ]; then
        systemctl restart wallclock-audio-manager.service wallclock-audio.service || warn "Avvio servizi audio non riuscito"
        if [ "$INSTALL_KIOSK" -eq 1 ]; then
            systemctl restart wallclock-kiosk.service || warn "Avvio wallclock-kiosk.service non riuscito"
        fi
    fi
fi

printf '\n============================================================\n'
printf ' Installazione WallClock completata!\n'
printf '============================================================\n'
printf ' Dashboard locale : http://127.0.0.1:8080/dashboard.html\n'
printf ' Configurazione   : %s/app/settings.json\n' "$INSTALL_DIR"
printf ' Config audio     : %s/audio/config.json\n' "$INSTALL_DIR"
printf '\n Prossimi passi consigliati:\n'
printf ' - Apri Impostazioni -> Impostazioni avanzate per configurare:\n'
printf '   * Programmazione oraria del display e luminosità\n'
printf '   * Speaker Bluetooth (facoltativo, con scansione e pairing da UI)\n'
printf '   * Monitoraggio Uptime Kuma (facoltativo, tramite URL Status Page)\n'
if [ "$NEEDS_REBOOT" -eq 1 ]; then
    printf '\n [!] È stato aggiunto dtoverlay=pwm-pio,gpio=18 in %s.\n' "$BOOT_CONFIG"
    printf '     Riavvia il Raspberry Pi 5 (sudo reboot) per attivare il PWM del buzzer\n'
    printf '     e applicare i nuovi gruppi dell'\''utente %s.\n' "$TARGET_USER"
fi
printf '============================================================\n'
