"use strict";

document.documentElement.dataset.theme =
    localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const isEmbedded = new URLSearchParams(window.location.search).has("embed");
if (isEmbedded) {
    document.documentElement.classList.add("is-embedded");
}

const brightnessUrl = "/api/brightness";
const displayApi = "/api/display-settings";
const screensaverApi = "/api/screensaver-settings";
const themeApi = "/api/theme-settings";
const weatherApi = "/api/weather";
const kumaApi = "/api/uptime-kuma-settings";
const audioApi = "/api/audio/settings";
const bluetoothApi = "/api/bluetooth";

// Elementi display / interfaccia
const brightnessSlider = document.getElementById("adv-brightness-slider");
const brightnessValue = document.getElementById("adv-brightness-value");
const clockSizeSelect = document.getElementById("adv-clock-size");
const themeModeSelect = document.getElementById("adv-theme-mode");
const themeSunNote = document.getElementById("adv-theme-sun-note");
const displayAlways = document.getElementById("adv-display-always");
const displaySchedule = document.getElementById("adv-display-schedule");
const displayTimes = document.getElementById("adv-display-times");
const displayOnTime = document.getElementById("adv-display-on-time");
const displayOffTime = document.getElementById("adv-display-off-time");
const displaySave = document.getElementById("adv-display-save");
const displayStatus = document.getElementById("adv-display-status");

// Elementi Salvaschermo
const ssEnabled = document.getElementById("ss-enabled");
const ssTimeout = document.getElementById("ss-timeout");
const ssShowSeconds = document.getElementById("ss-show-seconds");
const ssShowDate = document.getElementById("ss-show-date");
const ssShowWeather = document.getElementById("ss-show-weather");
const ssSave = document.getElementById("ss-save");
const ssPreview = document.getElementById("ss-preview");
const ssStatus = document.getElementById("ss-status");

// Elementi Meteo locale
const weatherEnabled = document.getElementById("weather-enabled");
const weatherSearchInput = document.getElementById("weather-search-input");
const weatherSearchBtn = document.getElementById("weather-search-btn");
const weatherSearchResults = document.getElementById("weather-search-results");
const weatherSelectedBox = document.getElementById("weather-selected-box");
const weatherSave = document.getElementById("weather-save");
const weatherDisable = document.getElementById("weather-disable");
const weatherStatus = document.getElementById("weather-status");

// Elementi Uptime Kuma
const kumaEnabled = document.getElementById("kuma-enabled");
const kumaStatusUrl = document.getElementById("kuma-status-url");
const kumaPreviewBox = document.getElementById("kuma-endpoints-preview");
const kumaPreviewConfig = document.getElementById("kuma-preview-config");
const kumaPreviewHeartbeat = document.getElementById("kuma-preview-heartbeat");
const kumaSave = document.getElementById("kuma-save");
const kumaDisable = document.getElementById("kuma-disable");
const kumaStatus = document.getElementById("kuma-status");

// Elementi audio generale
const audioEnabled = document.getElementById("audio-enabled");
const audioHourly = document.getElementById("audio-hourly");
const audioPending = document.getElementById("audio-pending");
const audioDown = document.getElementById("audio-down");
const audioOutputMode = document.getElementById("audio-output-mode");
const audioVolume = document.getElementById("audio-volume");
const audioVolumeValue = document.getElementById("audio-volume-value");
const audioMidiGain = document.getElementById("audio-midi-gain");
const audioMidiGainValue = document.getElementById("audio-midi-gain-value");
const audioSave = document.getElementById("audio-save");
const audioStatus = document.getElementById("audio-status");

// Elementi Bluetooth
const btRefresh = document.getElementById("bt-refresh");
const btSummary = document.getElementById("bt-summary");
const btPairedList = document.getElementById("bt-paired-list");
const btScan = document.getElementById("bt-scan");
const btStatus = document.getElementById("bt-status");
const btScanList = document.getElementById("bt-scan-list");

// Elementi suoni
const soundsStop = document.getElementById("sounds-stop");
const btWarning = document.getElementById("sounds-bt-warning");
const fileWarningsBox = document.getElementById("sounds-file-warnings");
const defaultSelects = {
    hourly: document.getElementById("sound-default-hourly"),
    pending: document.getElementById("sound-default-pending"),
    down: document.getElementById("sound-default-down"),
};
const hoursGrid = document.getElementById("hours-grid");
const overridesList = document.getElementById("overrides-list");
const overrideAdd = document.getElementById("override-add");
const soundsSave = document.getElementById("sounds-save");
const soundsStatus = document.getElementById("sounds-status");

// Modale eccezione
const overrideModal = document.getElementById("override-modal");
const overrideTitle = document.getElementById("override-modal-title");
const overrideClose = document.getElementById("override-modal-close");
const overrideHour = document.getElementById("override-hour");
const overrideSound = document.getElementById("override-sound");
const overrideScheduleNote = document.getElementById("override-schedule-note");
const overrideRemove = document.getElementById("override-remove");
const overrideTest = document.getElementById("override-test");
const overrideApply = document.getElementById("override-apply");

let availablePatterns = [];
let availableMidis = [];
let currentDisplay = { mode: "schedule", on_time: "07:00", off_time: "22:00" };
let currentSounds = {
    defaults: {
        hourly: { type: "default" },
        pending: { type: "default" },
        down: { type: "default" },
    },
    hourly_overrides: {},
};
let editingHour = null;

function setStatus(element, message, kind = "") {
    element.textContent = message;
    element.className = "adv-status";
    if (kind === "error") {
        element.classList.add("is-error");
    } else if (kind === "ok") {
        element.classList.add("is-ok");
    }
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        cache: "no-store",
        ...options,
    });
    let result;
    try {
        result = await response.json();
    } catch {
        throw new Error("Risposta non valida dal server.");
    }
    if (!response.ok || result.ok === false) {
        throw new Error(result.error || `Errore HTTP ${response.status}`);
    }
    return result;
}

function postJson(url, payload = {}) {
    return apiRequest(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
    });
}

function specToValue(spec) {
    if (!spec || spec.type === "default") {
        return "default:";
    }
    if (spec.type === "silent") {
        return "silent:";
    }
    return `${spec.type}:${spec.path || ""}`;
}

function valueToSpec(value) {
    const idx = value.indexOf(":");
    const type = idx >= 0 ? value.slice(0, idx) : "default";
    const path = idx >= 0 ? value.slice(idx + 1) : "";
    if (type === "default" || type === "silent") {
        return { type };
    }
    return { type, path };
}

function describeSpec(spec) {
    if (!spec || spec.type === "default") {
        return "Suono base (patterns.py)";
    }
    if (spec.type === "silent") {
        return "Silenzioso";
    }
    if (spec.type === "pattern") {
        const found = availablePatterns.find((item) => item.path === spec.path);
        return found ? `Pattern: ${found.name} (${found.path})` : `Pattern: ${spec.path} (non valido/mancante)`;
    }
    if (spec.type === "midi") {
        const found = availableMidis.find((item) => item.path === spec.path);
        return found ? `MIDI: ${found.path}` : `MIDI: ${spec.path} (mancante)`;
    }
    return "Suono base";
}

function hourInDisplaySchedule(hour) {
    if (!currentDisplay || currentDisplay.mode === "always") {
        return true;
    }
    const onH = parseInt((currentDisplay.on_time || "07:00").split(":")[0], 10);
    const onM = parseInt((currentDisplay.on_time || "07:00").split(":")[1], 10);
    const offH = parseInt((currentDisplay.off_time || "22:00").split(":")[0], 10);
    const offM = parseInt((currentDisplay.off_time || "22:00").split(":")[1], 10);
    const target = hour * 60;
    const onMin = onH * 60 + onM;
    const offMin = offH * 60 + offM;
    if (onMin < offMin) {
        return onMin <= target && target < offMin;
    }
    return target >= onMin || target < offMin;
}

function populateSoundSelect(selectEl, currentSpec) {
    selectEl.replaceChildren();

    const baseGroup = document.createElement("optgroup");
    baseGroup.label = "Base";
    const optDefault = document.createElement("option");
    optDefault.value = "default:";
    optDefault.textContent = "Standard (patterns.py)";
    const optSilent = document.createElement("option");
    optSilent.value = "silent:";
    optSilent.textContent = "Silenzioso";
    baseGroup.append(optDefault, optSilent);
    selectEl.append(baseGroup);

    const patGroup = document.createElement("optgroup");
    patGroup.label = "Patterns (.txt)";
    if (availablePatterns.length === 0) {
        const emptyPat = document.createElement("option");
        emptyPat.disabled = true;
        emptyPat.textContent = "Nessun pattern valido";
        patGroup.append(emptyPat);
    } else {
        availablePatterns.forEach((pat) => {
            const opt = document.createElement("option");
            opt.value = `pattern:${pat.path}`;
            opt.textContent = `${pat.name} (${pat.path})`;
            patGroup.append(opt);
        });
    }
    selectEl.append(patGroup);

    const midiGroup = document.createElement("optgroup");
    midiGroup.label = "MIDI (BT con fallback base)";
    if (availableMidis.length === 0) {
        const emptyMidi = document.createElement("option");
        emptyMidi.disabled = true;
        emptyMidi.textContent = "Nessun file MIDI";
        midiGroup.append(emptyMidi);
    } else {
        availableMidis.forEach((midi) => {
            const opt = document.createElement("option");
            opt.value = `midi:${midi.path}`;
            opt.textContent = midi.path;
            midiGroup.append(opt);
        });
    }
    selectEl.append(midiGroup);

    const wanted = specToValue(currentSpec);
    const hasOption = Array.from(selectEl.options).some((opt) => opt.value === wanted);
    if (!hasOption && currentSpec && (currentSpec.type === "pattern" || currentSpec.type === "midi")) {
        const missingOpt = document.createElement("option");
        missingOpt.value = wanted;
        missingOpt.textContent = `[Non trovato/invalido] ${currentSpec.path}`;
        selectEl.append(missingOpt);
    }
    selectEl.value = wanted;
}

function renderHoursGrid() {
    hoursGrid.replaceChildren();
    for (let hour = 0; hour < 24; hour++) {
        const key = String(hour);
        const override = currentSounds.hourly_overrides[key];
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "adv-hour-chip";
        chip.textContent = String(hour).padStart(2, "0");

        if (override) {
            if (override.type === "silent") {
                chip.classList.add("is-silent");
            } else {
                chip.classList.add("has-override");
            }
            chip.title = `${String(hour).padStart(2, "0")}:00 → ${describeSpec(override)}`;
        } else {
            chip.title = `${String(hour).padStart(2, "0")}:00 → suono predefinito`;
        }

        if (!hourInDisplaySchedule(hour)) {
            chip.classList.add("off-schedule");
            chip.title += " (display spento in quest'ora)";
        }

        chip.addEventListener("click", () => openOverrideModal(hour));
        hoursGrid.append(chip);
    }
}

function renderOverridesList() {
    overridesList.replaceChildren();
    const keys = Object.keys(currentSounds.hourly_overrides).sort((a, b) => Number(a) - Number(b));

    if (keys.length === 0) {
        const empty = document.createElement("p");
        empty.className = "adv-empty";
        empty.textContent = "Nessuna eccezione configurata: tutte le ore attive usano il segnale orario predefinito.";
        overridesList.append(empty);
        return;
    }

    keys.forEach((key) => {
        const hour = Number(key);
        const spec = currentSounds.hourly_overrides[key];
        const row = document.createElement("div");
        row.className = "adv-override-item";

        const hourEl = document.createElement("div");
        hourEl.className = "adv-override-hour";
        hourEl.textContent = `${String(hour).padStart(2, "0")}:00`;

        const desc = document.createElement("div");
        desc.className = "adv-override-desc";
        desc.textContent = describeSpec(spec);

        if (!hourInDisplaySchedule(hour)) {
            const tag = document.createElement("span");
            tag.className = "adv-override-tag";
            tag.textContent = "Fuori fascia display";
            desc.append(tag);
        }

        const actions = document.createElement("div");
        actions.className = "adv-override-actions";

        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "adv-btn";
        editBtn.textContent = "Modifica";
        editBtn.addEventListener("click", () => openOverrideModal(hour));

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "adv-btn danger";
        delBtn.textContent = "Rimuovi";
        delBtn.addEventListener("click", () => {
            delete currentSounds.hourly_overrides[key];
            renderHoursGrid();
            renderOverridesList();
            setStatus(soundsStatus, "Modifiche non ancora salvate.");
        });

        actions.append(editBtn, delBtn);
        row.append(hourEl, desc, actions);
        overridesList.append(row);
    });
}

function openOverrideModal(hour = null) {
    editingHour = hour;
    overrideHour.replaceChildren();
    for (let h = 0; h < 24; h++) {
        const opt = document.createElement("option");
        opt.value = String(h);
        const suffix = currentSounds.hourly_overrides[String(h)] ? " (eccezione)" : "";
        opt.textContent = `${String(h).padStart(2, "0")}:00${suffix}`;
        overrideHour.append(opt);
    }

    const selectedHour = hour !== null ? hour : 19;
    overrideHour.value = String(selectedHour);
    const existing = currentSounds.hourly_overrides[String(selectedHour)];
    overrideTitle.textContent = existing ? `Modifica eccezione ${String(selectedHour).padStart(2, "0")}:00` : "Nuova eccezione oraria";
    populateSoundSelect(overrideSound, existing || { type: "default" });
    overrideRemove.hidden = !existing;
    updateOverrideScheduleNote();
    overrideModal.hidden = false;
}

function updateOverrideScheduleNote() {
    const h = Number(overrideHour.value);
    if (hourInDisplaySchedule(h)) {
        overrideScheduleNote.textContent = "In base alla programmazione attuale il display è acceso a quest'ora.";
    } else {
        overrideScheduleNote.textContent = "Attenzione: a quest'ora il display è spento secondo la programmazione attuale, quindi il suono non verrà riprodotto.";
    }
}

function closeOverrideModal() {
    overrideModal.hidden = true;
}

async function testSpec(spec, eventName, statusEl) {
    try {
        const result = await postJson("/api/sounds/test", { spec, event: eventName });
        setStatus(statusEl, result.message || "Prova avviata.", "ok");
        await refreshPlaybackStatus();
    } catch (error) {
        setStatus(statusEl, error.message, "error");
    }
}

async function loadSoundsSettings() {
    try {
        const data = await apiRequest("/api/sounds/settings");
        currentSounds = data.sounds;
        availablePatterns = data.patterns || [];
        availableMidis = data.midis || [];
        currentDisplay = data.display || currentDisplay;
        btWarning.hidden = Boolean(data.bluetooth_available) || data.audio_output === "buzzer";

        if (Array.isArray(data.warnings) && data.warnings.length > 0) {
            fileWarningsBox.replaceChildren();
            const title = document.createElement("strong");
            title.textContent = "Attenzione: alcuni suoni configurati non sono validi";
            fileWarningsBox.append(title);
            data.warnings.forEach((msg) => {
                const line = document.createElement("span");
                line.textContent = msg;
                fileWarningsBox.append(line);
            });
            fileWarningsBox.hidden = false;
        } else {
            fileWarningsBox.hidden = true;
        }

        Object.keys(defaultSelects).forEach((key) => {
            populateSoundSelect(defaultSelects[key], currentSounds.defaults[key]);
        });

        renderHoursGrid();
        renderOverridesList();
    } catch (error) {
        setStatus(soundsStatus, error.message, "error");
    }
}

async function saveSoundsSettings() {
    const payload = {
        defaults: {
            hourly: valueToSpec(defaultSelects.hourly.value),
            pending: valueToSpec(defaultSelects.pending.value),
            down: valueToSpec(defaultSelects.down.value),
        },
        hourly_overrides: currentSounds.hourly_overrides,
    };

    soundsSave.disabled = true;
    setStatus(soundsStatus, "Salvataggio in corso...");
    try {
        const result = await postJson("/api/sounds/settings", payload);
        currentSounds = result.sounds;
        await loadSoundsSettings();
        setStatus(soundsStatus, "Suoni e orari salvati e attivi immediatamente.", "ok");
    } catch (error) {
        setStatus(soundsStatus, error.message, "error");
    } finally {
        soundsSave.disabled = false;
    }
}

// --- Uptime Kuma ---

let savedKumaEnabled = false;

function deriveKumaEndpoints(rawUrl) {
    const trimmed = String(rawUrl || "").trim();
    if (!trimmed) return null;
    try {
        const parsed = new URL(trimmed);
        if (parsed.protocol !== "http:" && parsed.protocol !== "https:") return null;
        if (!parsed.hostname) return null;
        const match = parsed.pathname.match(/^(.*?)\/status\/([^/?#]+)\/*$/);
        if (!match) return null;
        const basePath = match[1].replace(/\/+$/, "");
        const slug = match[2];
        const origin = `${parsed.protocol}//${parsed.host}`;
        return {
            config: `${origin}${basePath}/api/status-page/${slug}`,
            heartbeat: `${origin}${basePath}/api/status-page/heartbeat/${slug}`,
        };
    } catch {
        return null;
    }
}

function updateKumaPreview() {
    const endpoints = deriveKumaEndpoints(kumaStatusUrl.value);
    if (endpoints) {
        kumaPreviewConfig.textContent = endpoints.config;
        kumaPreviewHeartbeat.textContent = endpoints.heartbeat;
        kumaPreviewBox.hidden = false;
    } else {
        kumaPreviewBox.hidden = true;
    }
    kumaDisable.disabled = !savedKumaEnabled;
}

async function loadKumaSettings() {
    try {
        const data = await apiRequest(kumaApi);
        savedKumaEnabled = Boolean(data.enabled);
        kumaEnabled.checked = savedKumaEnabled;
        kumaStatusUrl.value = data.status_page_url || "";
        updateKumaPreview();
        if (data.error) {
            setStatus(kumaStatus, data.error, "error");
        } else if (data.enabled && data.configured) {
            setStatus(kumaStatus, "Monitoraggio attivo.", "ok");
        } else if (data.enabled && !data.configured) {
            setStatus(kumaStatus, "Inserisci l'URL della status page e salva.");
        } else {
            setStatus(kumaStatus, "Monitoraggio disabilitato.");
        }
    } catch (error) {
        setStatus(kumaStatus, "Impossibile caricare la configurazione Uptime Kuma", "error");
    }
}

async function saveKumaSettings(enabled) {
    const status_page_url = kumaStatusUrl.value.trim();
    if (enabled && !status_page_url) {
        setStatus(kumaStatus, "Inserisci l'URL della status page pubblica di Uptime Kuma.", "error");
        return;
    }
    kumaSave.disabled = true;
    kumaDisable.disabled = true;
    setStatus(kumaStatus, "Salvataggio...");
    try {
        const result = await postJson(kumaApi, { enabled, status_page_url });
        const data = result.uptime_kuma || {};
        savedKumaEnabled = Boolean(data.enabled);
        kumaEnabled.checked = savedKumaEnabled;
        kumaStatusUrl.value = data.status_page_url || "";
        updateKumaPreview();
        if (data.enabled && data.configured) {
            setStatus(kumaStatus, "Configurazione Uptime Kuma salvata e attiva.", "ok");
        } else {
            setStatus(kumaStatus, "Monitoraggio Uptime Kuma disabilitato.", "ok");
        }
    } catch (error) {
        setStatus(kumaStatus, error.message, "error");
    } finally {
        kumaSave.disabled = false;
        kumaDisable.disabled = !savedKumaEnabled;
    }
}

// --- Audio generale e volumi ---

function updateAudioSliderLabels() {
    audioVolumeValue.textContent = `${audioVolume.value}%`;
    audioMidiGainValue.textContent = `${audioMidiGain.value}%`;
}

async function loadAudioSettings() {
    try {
        const data = await apiRequest(audioApi);
        const audio = data.audio || {};
        audioEnabled.checked = Boolean(audio.enabled);
        audioHourly.checked = Boolean(audio.hourly_chime);
        audioPending.checked = Boolean(audio.uptime_kuma_pending);
        audioDown.checked = Boolean(audio.uptime_kuma_down);
        audioOutputMode.value = audio.output === "buzzer" ? "buzzer" : "bluetooth";
        audioVolume.value = String(Math.round((audio.volume ?? 0.35) * 100));
        audioMidiGain.value = String(Math.round((audio.midi_gain ?? 0.8) * 100));
        updateAudioSliderLabels();
        setStatus(audioStatus, audio.enabled ? "Audio attivo." : "Sistema audio disabilitato.");
    } catch (error) {
        setStatus(audioStatus, "Impossibile caricare le impostazioni audio", "error");
    }
}

async function saveAudioSettings() {
    const payload = {
        enabled: audioEnabled.checked,
        hourly_chime: audioHourly.checked,
        uptime_kuma_pending: audioPending.checked,
        uptime_kuma_down: audioDown.checked,
        output: audioOutputMode.value,
        volume: Number(audioVolume.value) / 100,
        midi_gain: Number(audioMidiGain.value) / 100,
    };

    audioSave.disabled = true;
    setStatus(audioStatus, "Salvataggio...");
    try {
        await postJson(audioApi, payload);
        setStatus(audioStatus, "Impostazioni audio salvate e attive immediatamente.", "ok");
        await Promise.allSettled([loadSoundsSettings(), loadBluetoothStatus()]);
    } catch (error) {
        setStatus(audioStatus, error.message, "error");
    } finally {
        audioSave.disabled = false;
    }
}

// --- Speaker Bluetooth ---

let btBusy = false;

function setBluetoothBusy(busy) {
    btBusy = busy;
    btRefresh.disabled = busy;
    btScan.disabled = busy;
    btPairedList.querySelectorAll("button").forEach((btn) => { btn.disabled = busy; });
    btScanList.querySelectorAll("button").forEach((btn) => { btn.disabled = busy; });
}

function createBadge(text, kind = "") {
    const badge = document.createElement("span");
    badge.className = "adv-bt-badge";
    if (kind) badge.classList.add(kind);
    badge.textContent = text;
    return badge;
}

function renderBluetoothStatus(data) {
    const controller = data.controller || {};
    const selected = data.selected_device;
    const paired = Array.isArray(data.paired_devices) ? data.paired_devices : [];

    if (!controller.available) {
        btSummary.textContent = "Adattatore Bluetooth non rilevato su questo sistema (verrà usato il buzzer GPIO18).";
    } else if (data.output_mode === "buzzer") {
        btSummary.textContent = selected
            ? `Modalità Solo buzzer attiva. Speaker salvato: ${selected.name} (${selected.mac}).`
            : "Modalità Solo buzzer attiva (nessuno speaker Bluetooth configurato).";
    } else if (selected) {
        const stateLabel = selected.a2dp_ready
            ? "Connesso · A2DP pronto"
            : (selected.connected ? "Connesso" : "Non connesso (fallback su buzzer)");
        btSummary.textContent = `Speaker attivo: ${selected.name} (${selected.mac}) · ${stateLabel}`;
    } else {
        btSummary.textContent = "Nessuno speaker Bluetooth selezionato. Avvia una scansione o sceglilo tra i dispositivi associati.";
    }

    btPairedList.replaceChildren();
    if (!controller.available) {
        const empty = document.createElement("p");
        empty.className = "adv-empty";
        empty.textContent = "Bluetooth non disponibile.";
        btPairedList.append(empty);
        return;
    }

    if (paired.length === 0) {
        const empty = document.createElement("p");
        empty.className = "adv-empty";
        empty.textContent = "Nessun dispositivo Bluetooth associato.";
        btPairedList.append(empty);
        return;
    }

    paired.forEach((dev) => {
        const row = document.createElement("div");
        row.className = "adv-bt-item";
        if (dev.selected) row.classList.add("is-selected");

        const info = document.createElement("div");
        info.className = "adv-bt-info";

        const nameEl = document.createElement("div");
        nameEl.className = "adv-bt-name";
        nameEl.textContent = dev.name || dev.mac;

        const meta = document.createElement("div");
        meta.className = "adv-bt-meta";
        const macSpan = document.createElement("span");
        macSpan.textContent = dev.mac;
        meta.append(macSpan);

        if (dev.selected) meta.append(createBadge("Speaker attivo", "is-primary"));
        if (dev.is_audio) {
            meta.append(createBadge("Audio"));
        } else {
            meta.append(createBadge("Altro"));
        }
        if (dev.a2dp_ready) {
            meta.append(createBadge("A2DP pronto", "is-good"));
        } else if (dev.connected) {
            meta.append(createBadge("Connesso", "is-good"));
        } else {
            meta.append(createBadge("Disconnesso"));
        }

        info.append(nameEl, meta);

        const actions = document.createElement("div");
        actions.className = "adv-bt-actions";

        if (!dev.selected && dev.is_audio) {
            const selectBtn = document.createElement("button");
            selectBtn.type = "button";
            selectBtn.className = "adv-btn primary";
            selectBtn.textContent = "Usa come speaker";
            selectBtn.addEventListener("click", () => runBluetoothAction("select", dev.mac, `Selezione di ${dev.name}...`));
            actions.append(selectBtn);
        }

        const connBtn = document.createElement("button");
        connBtn.type = "button";
        connBtn.className = "adv-btn";
        if (dev.connected) {
            connBtn.textContent = "Disconnetti";
            connBtn.addEventListener("click", () => runBluetoothAction("disconnect", dev.mac, `Disconnessione di ${dev.name}...`));
        } else {
            connBtn.textContent = "Connetti";
            connBtn.addEventListener("click", () => runBluetoothAction("connect", dev.mac, `Connessione a ${dev.name}...`));
        }
        actions.append(connBtn);

        const rmBtn = document.createElement("button");
        rmBtn.type = "button";
        rmBtn.className = "adv-btn danger";
        rmBtn.textContent = "Rimuovi";
        rmBtn.addEventListener("click", () => {
            const extra = dev.is_audio ? "" : "\nAttenzione: non sembra uno speaker audio (potrebbe essere un mouse o una tastiera).";
            if (!window.confirm(`Rimuovere l'associazione Bluetooth con "${dev.name}" (${dev.mac})?${extra}`)) {
                return;
            }
            runBluetoothAction("remove", dev.mac, `Rimozione di ${dev.name}...`);
        });
        actions.append(rmBtn);

        row.append(info, actions);
        btPairedList.append(row);
    });
}

function renderBluetoothScanResults(devices) {
    btScanList.replaceChildren();
    const candidates = (devices || []).filter((dev) => !dev.paired);
    if (candidates.length === 0) {
        const empty = document.createElement("p");
        empty.className = "adv-empty";
        empty.textContent = "Nessun nuovo dispositivo Bluetooth trovato. Assicurati che lo speaker sia acceso e in modalità pairing.";
        btScanList.append(empty);
        btScanList.hidden = false;
        return;
    }

    candidates.forEach((dev) => {
        const row = document.createElement("div");
        row.className = "adv-bt-item";

        const info = document.createElement("div");
        info.className = "adv-bt-info";

        const nameEl = document.createElement("div");
        nameEl.className = "adv-bt-name";
        nameEl.textContent = dev.name || dev.mac;

        const meta = document.createElement("div");
        meta.className = "adv-bt-meta";
        const macSpan = document.createElement("span");
        macSpan.textContent = dev.mac;
        meta.append(macSpan);
        if (dev.is_audio) meta.append(createBadge("Audio", "is-primary"));

        info.append(nameEl, meta);

        const actions = document.createElement("div");
        actions.className = "adv-bt-actions";
        const pairBtn = document.createElement("button");
        pairBtn.type = "button";
        pairBtn.className = "adv-btn primary";
        pairBtn.textContent = "Associa e usa";
        pairBtn.addEventListener("click", () => runBluetoothAction("pair", dev.mac, `Associazione con ${dev.name || dev.mac}...`));
        actions.append(pairBtn);

        row.append(info, actions);
        btScanList.append(row);
    });
    btScanList.hidden = false;
}

async function loadBluetoothStatus() {
    try {
        const data = await apiRequest(`${bluetoothApi}/status`);
        renderBluetoothStatus(data);
    } catch (error) {
        btSummary.textContent = "Impossibile leggere lo stato Bluetooth.";
        setStatus(btStatus, error.message, "error");
    }
}

async function runBluetoothScan() {
    if (btBusy) return;
    setBluetoothBusy(true);
    setStatus(btStatus, "Scansione Bluetooth in corso (10 secondi)...");
    try {
        const data = await postJson(`${bluetoothApi}/scan`, { duration: 10 });
        renderBluetoothScanResults(data.devices || []);
        setStatus(btStatus, "Scansione completata.", "ok");
    } catch (error) {
        setStatus(btStatus, error.message, "error");
    } finally {
        setBluetoothBusy(false);
    }
}

async function runBluetoothAction(action, mac, progressText) {
    if (btBusy) return;
    setBluetoothBusy(true);
    setStatus(btStatus, progressText);
    try {
        const data = await postJson(`${bluetoothApi}/${action}`, { mac });
        renderBluetoothStatus(data);
        if (action === "pair") {
            btScanList.hidden = true;
            btScanList.replaceChildren();
        }
        setStatus(btStatus, data.message || "Operazione completata.", "ok");
        await Promise.allSettled([loadAudioSettings(), loadSoundsSettings()]);
    } catch (error) {
        setStatus(btStatus, error.message, "error");
    } finally {
        setBluetoothBusy(false);
    }
}

// --- Salvaschermo HTML5 ---

function currentScreensaverPayload() {
    return {
        enabled: ssEnabled.checked,
        timeout_minutes: Number(ssTimeout.value) || 5,
        show_seconds: ssShowSeconds.checked,
        show_date: ssShowDate.checked,
        show_weather: ssShowWeather.checked,
    };
}

async function loadScreensaverSettings() {
    try {
        const data = await apiRequest(screensaverApi);
        const ss = data.screensaver || {};
        ssEnabled.checked = Boolean(ss.enabled);
        const timeoutVal = String(ss.timeout_minutes || 5);
        if (!Array.from(ssTimeout.options).some((opt) => opt.value === timeoutVal)) {
            const customOpt = document.createElement("option");
            customOpt.value = timeoutVal;
            customOpt.textContent = `${timeoutVal} minuti`;
            ssTimeout.append(customOpt);
        }
        ssTimeout.value = timeoutVal;
        ssShowSeconds.checked = Boolean(ss.show_seconds);
        ssShowDate.checked = ss.show_date !== false;
        ssShowWeather.checked = ss.show_weather !== false;
        setStatus(
            ssStatus,
            ss.enabled
                ? `Salvaschermo attivo (${timeoutVal} min di inattività).`
                : "Salvaschermo disabilitato."
        );
    } catch {
        setStatus(ssStatus, "Impossibile caricare le impostazioni del salvaschermo", "error");
    }
}

async function saveScreensaverSettings() {
    const payload = currentScreensaverPayload();
    ssSave.disabled = true;
    setStatus(ssStatus, "Salvataggio...");
    try {
        const result = await postJson(screensaverApi, payload);
        const saved = result.screensaver || payload;
        if (isEmbedded && window.parent) {
            window.parent.postMessage(
                { type: "wallclock-screensaver-updated", config: saved },
                window.location.origin
            );
        } else {
            window.dispatchEvent(new CustomEvent("wallclock-screensaver-updated", { detail: saved }));
        }
        setStatus(
            ssStatus,
            saved.enabled
                ? `Salvaschermo salvato e attivo (${saved.timeout_minutes} min).`
                : "Salvaschermo disabilitato.",
            "ok"
        );
    } catch (error) {
        setStatus(ssStatus, error.message, "error");
    } finally {
        ssSave.disabled = false;
    }
}

function previewScreensaver() {
    const cfg = { ...currentScreensaverPayload(), enabled: true };
    if (isEmbedded && window.parent) {
        window.parent.postMessage(
            { type: "wallclock-screensaver-preview", config: cfg },
            window.location.origin
        );
    } else if (typeof window.__wallclockPreviewScreensaver === "function") {
        window.__wallclockPreviewScreensaver(cfg);
    }
}

// --- Meteo locale e località ---

let selectedWeatherLocation = null;
let savedWeatherEnabled = false;

function renderSelectedWeatherBox(sun = null) {
    if (!selectedWeatherLocation || !selectedWeatherLocation.name) {
        weatherSelectedBox.textContent = "Nessuna località selezionata. Cerca la tua città qui sopra (es. Milano o Roma).";
        weatherDisable.disabled = !savedWeatherEnabled;
        return;
    }
    const label = selectedWeatherLocation.label || selectedWeatherLocation.name;
    const coords = `${Number(selectedWeatherLocation.latitude).toFixed(4)}, ${Number(selectedWeatherLocation.longitude).toFixed(4)}`;
    const sunPart = sun && sun.sunrise_hm && sun.sunset_hm
        ? ` · Alba ${sun.sunrise_hm} · Tramonto ${sun.sunset_hm}`
        : "";
    weatherSelectedBox.textContent = `Località selezionata: ${label} (${coords})${sunPart}`;
    weatherDisable.disabled = !savedWeatherEnabled;
}

async function loadWeatherSettings() {
    try {
        const data = await apiRequest(`${weatherApi}/settings`);
        const w = data.weather || {};
        savedWeatherEnabled = Boolean(w.enabled);
        weatherEnabled.checked = savedWeatherEnabled;
        if (w.has_location) {
            selectedWeatherLocation = {
                name: w.name,
                country: w.country || "",
                admin1: w.admin1 || "",
                label: w.label || w.name,
                latitude: w.latitude,
                longitude: w.longitude,
            };
        } else {
            selectedWeatherLocation = null;
        }
        renderSelectedWeatherBox(data.sun || null);
        if (w.enabled && w.configured) {
            setStatus(weatherStatus, "Meteo locale attivo.", "ok");
        } else if (w.has_location) {
            setStatus(weatherStatus, "Meteo locale disabilitato (località conservata per il tema Alba–Tramonto).");
        } else {
            setStatus(weatherStatus, "Meteo locale non configurato.");
        }
    } catch {
        setStatus(weatherStatus, "Impossibile caricare la configurazione Meteo", "error");
    }
}

async function searchWeatherLocations() {
    const query = weatherSearchInput.value.trim();
    if (query.length < 2) {
        setStatus(weatherStatus, "Inserisci almeno 2 caratteri per cercare una località.", "error");
        return;
    }
    weatherSearchBtn.disabled = true;
    setStatus(weatherStatus, `Ricerca "${query}" in corso...`);
    try {
        const data = await apiRequest(`${weatherApi}/search?q=${encodeURIComponent(query)}`);
        const results = Array.isArray(data.results) ? data.results : [];
        weatherSearchResults.replaceChildren();

        if (results.length === 0) {
            const empty = document.createElement("p");
            empty.className = "adv-empty";
            empty.textContent = "Nessuna località trovata. Prova con il nome della città in italiano o inglese.";
            weatherSearchResults.append(empty);
            weatherSearchResults.hidden = false;
            setStatus(weatherStatus, "Nessun risultato trovato.");
            return;
        }

        results.forEach((loc) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "adv-weather-option";

            const title = document.createElement("span");
            title.textContent = loc.label || loc.name;

            const coords = document.createElement("small");
            coords.textContent = `${Number(loc.latitude).toFixed(2)}, ${Number(loc.longitude).toFixed(2)}`;

            btn.append(title, coords);
            btn.addEventListener("click", () => {
                selectedWeatherLocation = loc;
                weatherEnabled.checked = true;
                weatherSearchResults.hidden = true;
                weatherSearchResults.replaceChildren();
                renderSelectedWeatherBox(null);
                setStatus(weatherStatus, "Località selezionata: premi Salva Meteo per applicare.");
            });
            weatherSearchResults.append(btn);
        });

        weatherSearchResults.hidden = false;
        setStatus(weatherStatus, `Trovate ${results.length} località: seleziona quella desiderata.`, "ok");
    } catch (error) {
        setStatus(weatherStatus, error.message, "error");
    } finally {
        weatherSearchBtn.disabled = false;
    }
}

async function saveWeatherSettings(enabled) {
    if (enabled && (!selectedWeatherLocation || !selectedWeatherLocation.name)) {
        setStatus(weatherStatus, "Cerca e seleziona prima una località.", "error");
        return;
    }
    const payload = {
        enabled: Boolean(enabled),
        name: selectedWeatherLocation ? selectedWeatherLocation.name : "",
        country: selectedWeatherLocation ? (selectedWeatherLocation.country || "") : "",
        admin1: selectedWeatherLocation ? (selectedWeatherLocation.admin1 || "") : "",
        latitude: selectedWeatherLocation ? selectedWeatherLocation.latitude : null,
        longitude: selectedWeatherLocation ? selectedWeatherLocation.longitude : null,
        interval_minutes: 15,
    };

    weatherSave.disabled = true;
    weatherDisable.disabled = true;
    setStatus(weatherStatus, "Salvataggio...");
    try {
        const result = await postJson(`${weatherApi}/settings`, payload);
        const w = result.weather || {};
        savedWeatherEnabled = Boolean(w.enabled);
        weatherEnabled.checked = savedWeatherEnabled;
        renderSelectedWeatherBox(result.sun || null);
        if (result.theme) {
            applyThemeInfo(result.theme);
        }
        if (w.enabled && w.configured) {
            setStatus(weatherStatus, "Meteo locale salvato e attivo.", "ok");
        } else {
            setStatus(weatherStatus, "Meteo locale disabilitato.", "ok");
        }
    } catch (error) {
        setStatus(weatherStatus, error.message, "error");
    } finally {
        weatherSave.disabled = false;
        weatherDisable.disabled = !savedWeatherEnabled;
    }
}

// --- Display e interfaccia ---

function applyThemeInfo(info) {
    if (!info) return;
    const effective = info.effective === "light" ? "light" : "dark";
    const mode = ["dark", "light", "auto"].includes(info.mode) ? info.mode : effective;
    document.documentElement.dataset.theme = effective;
    themeModeSelect.value = mode;
    localStorage.setItem("wallclock-theme", effective);
    localStorage.setItem("wallclock-theme-mode", mode);

    if (mode === "auto" && info.sun) {
        const phase = effective === "light" ? "Giorno (tema chiaro)" : "Notte (tema scuro)";
        const times = info.sun.sunrise_hm && info.sun.sunset_hm
            ? `Alba ${info.sun.sunrise_hm} · Tramonto ${info.sun.sunset_hm}`
            : "";
        const sourceNote = info.sun.configured
            ? times
            : `${times} (fascia predefinita: seleziona una località nella sezione Meteo per alba/tramonto esatti)`;
        themeSunNote.textContent = `Tema automatico attivo · ${phase} · ${sourceNote}`;
        themeSunNote.hidden = false;
    } else {
        themeSunNote.hidden = true;
        themeSunNote.textContent = "";
    }

    if (isEmbedded && window.parent) {
        window.parent.postMessage({ type: "wallclock-theme", value: effective, mode }, window.location.origin);
    }
}

async function loadThemeSettings() {
    try {
        const info = await apiRequest(themeApi);
        applyThemeInfo(info);
    } catch {
        const fallback = document.documentElement.dataset.theme === "light" ? "light" : "dark";
        themeModeSelect.value = localStorage.getItem("wallclock-theme-mode") || fallback;
    }
}

function updateDisplayModeUI() {
    const always = displayAlways.checked;
    displayTimes.style.opacity = always ? "0.4" : "1";
    displayOnTime.disabled = always;
    displayOffTime.disabled = always;
}

async function loadBrightness() {
    try {
        const response = await fetch(brightnessUrl, { cache: "no-store" });
        if (!response.ok) throw new Error();
        const data = await response.json();
        brightnessSlider.min = data.minimum;
        brightnessSlider.max = data.maximum;
        brightnessSlider.value = data.brightness;
        brightnessValue.textContent = `${Math.round(data.brightness / data.maximum * 100)}%`;
    } catch {
        brightnessValue.textContent = "Non disponibile";
    }
}

async function loadDisplaySettings() {
    try {
        const data = await apiRequest(displayApi);
        currentDisplay = data;
        if (data.mode === "always") {
            displayAlways.checked = true;
        } else {
            displaySchedule.checked = true;
        }
        displayOnTime.value = data.on_time || "07:00";
        displayOffTime.value = data.off_time || "22:00";
        updateDisplayModeUI();
    } catch {
        setStatus(displayStatus, "Impossibile caricare le impostazioni", "error");
    }
}

async function refreshPlaybackStatus() {
    try {
        const status = await apiRequest("/api/patterns/status");
        soundsStop.disabled = !["pattern", "midi", "hourly"].includes(status.playing);
    } catch {
        soundsStop.disabled = true;
    }
}

async function updateTimestamp() {
    const updatedAt = document.getElementById("updated-at");
    if (!updatedAt) return;
    try {
        const response = await fetch("/data.json", { cache: "no-store" });
        if (!response.ok) throw new Error();
        const data = await response.json();
        updatedAt.textContent = data.updated_at
            ? `Aggiornato alle ${new Date(data.updated_at).toLocaleTimeString("it-IT")}`
            : "Dati aggiornati";
    } catch {
        updatedAt.textContent = "Errore aggiornamento";
    }
}

// Event listener
themeModeSelect.value = localStorage.getItem("wallclock-theme-mode") || document.documentElement.dataset.theme;
clockSizeSelect.value = localStorage.getItem("wallclock-clock-size") || "large";

themeModeSelect.addEventListener("change", async (event) => {
    const mode = event.target.value;
    try {
        const info = await postJson(themeApi, { mode });
        applyThemeInfo(info);
    } catch (error) {
        setStatus(displayStatus, error.message, "error");
    }
});

weatherSearchBtn.addEventListener("click", searchWeatherLocations);
weatherSearchInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        event.preventDefault();
        searchWeatherLocations();
    }
});
weatherEnabled.addEventListener("change", () => {
    setStatus(weatherStatus, "Modifiche non ancora salvate.");
});
weatherSave.addEventListener("click", () => saveWeatherSettings(weatherEnabled.checked));
weatherDisable.addEventListener("click", () => saveWeatherSettings(false));

[ssEnabled, ssTimeout, ssShowSeconds, ssShowDate, ssShowWeather].forEach((el) => {
    el.addEventListener("change", () => setStatus(ssStatus, "Modifiche non ancora salvate."));
});
ssSave.addEventListener("click", saveScreensaverSettings);
ssPreview.addEventListener("click", previewScreensaver);

clockSizeSelect.addEventListener("change", (event) => {
    localStorage.setItem("wallclock-clock-size", event.target.value);
    if (isEmbedded && window.parent) {
        window.parent.postMessage({ type: "wallclock-clock-size", value: event.target.value }, window.location.origin);
    }
});

brightnessSlider.addEventListener("change", async (event) => {
    const value = Number(event.target.value);
    try {
        const response = await fetch(brightnessUrl, { method: "POST", body: String(value) });
        if (!response.ok) throw new Error();
        const data = await response.json();
        const maximum = data.maximum || Number(brightnessSlider.max) || 255;
        brightnessValue.textContent = `${Math.round(data.brightness / maximum * 100)}%`;
    } catch {
        brightnessValue.textContent = "Errore";
    }
});

displayAlways.addEventListener("change", updateDisplayModeUI);
displaySchedule.addEventListener("change", updateDisplayModeUI);

kumaEnabled.addEventListener("change", () => {
    updateKumaPreview();
    setStatus(kumaStatus, "Modifiche non ancora salvate.");
});
kumaStatusUrl.addEventListener("input", () => {
    updateKumaPreview();
    setStatus(kumaStatus, "Modifiche non ancora salvate.");
});
kumaSave.addEventListener("click", () => saveKumaSettings(kumaEnabled.checked));
kumaDisable.addEventListener("click", () => saveKumaSettings(false));

[audioEnabled, audioHourly, audioPending, audioDown, audioOutputMode].forEach((el) => {
    el.addEventListener("change", () => setStatus(audioStatus, "Modifiche non ancora salvate."));
});
[audioVolume, audioMidiGain].forEach((el) => {
    el.addEventListener("input", () => {
        updateAudioSliderLabels();
        setStatus(audioStatus, "Modifiche non ancora salvate.");
    });
});
audioSave.addEventListener("click", saveAudioSettings);

btRefresh.addEventListener("click", async () => {
    if (btBusy) return;
    setBluetoothBusy(true);
    setStatus(btStatus, "Aggiornamento stato...");
    try {
        await loadBluetoothStatus();
        setStatus(btStatus, "Stato aggiornato.", "ok");
    } finally {
        setBluetoothBusy(false);
    }
});
btScan.addEventListener("click", runBluetoothScan);

displaySave.addEventListener("click", async () => {
    const mode = displayAlways.checked ? "always" : "schedule";
    const on_time = displayOnTime.value;
    const off_time = displayOffTime.value;
    if (mode === "schedule" && (!on_time || !off_time || on_time === off_time)) {
        setStatus(displayStatus, "Inserisci due orari diversi", "error");
        return;
    }
    displaySave.disabled = true;
    setStatus(displayStatus, "Salvataggio...");
    try {
        const result = await postJson(displayApi, { mode, on_time, off_time });
        currentDisplay = result.display;
        setStatus(displayStatus, "Programmazione salvata.", "ok");
        renderHoursGrid();
        renderOverridesList();
    } catch (error) {
        setStatus(displayStatus, error.message, "error");
    } finally {
        displaySave.disabled = false;
    }
});

document.querySelectorAll("[data-test-event]").forEach((button) => {
    button.addEventListener("click", () => {
        const eventKey = button.dataset.testEvent;
        testSpec(valueToSpec(defaultSelects[eventKey].value), eventKey, soundsStatus);
    });
});

Object.values(defaultSelects).forEach((selectEl) => {
    selectEl.addEventListener("change", () => {
        setStatus(soundsStatus, "Modifiche non ancora salvate.");
    });
});

overrideAdd.addEventListener("click", () => openOverrideModal(null));
overrideClose.addEventListener("click", closeOverrideModal);
overrideHour.addEventListener("change", () => {
    const existing = currentSounds.hourly_overrides[overrideHour.value];
    overrideRemove.hidden = !existing;
    updateOverrideScheduleNote();
});
overrideTest.addEventListener("click", () => {
    testSpec(valueToSpec(overrideSound.value), "hourly", soundsStatus);
});
overrideRemove.addEventListener("click", () => {
    delete currentSounds.hourly_overrides[overrideHour.value];
    closeOverrideModal();
    renderHoursGrid();
    renderOverridesList();
    setStatus(soundsStatus, "Modifiche non ancora salvate.");
});
overrideApply.addEventListener("click", () => {
    const key = overrideHour.value;
    const spec = valueToSpec(overrideSound.value);
    if (spec.type === "default") {
        delete currentSounds.hourly_overrides[key];
    } else {
        currentSounds.hourly_overrides[key] = spec;
    }
    closeOverrideModal();
    renderHoursGrid();
    renderOverridesList();
    setStatus(soundsStatus, "Modifiche non ancora salvate.");
});
overrideModal.addEventListener("click", (event) => {
    if (event.target === overrideModal) {
        closeOverrideModal();
    }
});

soundsSave.addEventListener("click", saveSoundsSettings);

soundsStop.addEventListener("click", async () => {
    try {
        await postJson("/api/sounds/stop");
        await refreshPlaybackStatus();
    } catch (error) {
        setStatus(soundsStatus, error.message, "error");
    }
});

async function initializeSettingsPage() {
    await Promise.allSettled([
        loadBrightness(),
        loadThemeSettings(),
        loadDisplaySettings(),
        loadScreensaverSettings(),
        loadWeatherSettings(),
        loadKumaSettings(),
        loadAudioSettings(),
        loadBluetoothStatus(),
        loadSoundsSettings(),
        refreshPlaybackStatus(),
        updateTimestamp(),
    ]);

    window.setInterval(updateTimestamp, 5000);
    window.setInterval(refreshPlaybackStatus, 3000);
}

initializeSettingsPage();
