"use strict";

document.documentElement.dataset.theme =
    localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const i18n = window.WallClockI18n;
const t = (key, vars) => (i18n ? i18n.t(key, vars) : key);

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
const languageSelect = document.getElementById("adv-language");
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
const kumaPollPreset = document.getElementById("kuma-poll-preset");
const kumaPreviewBox = document.getElementById("kuma-endpoints-preview");
const kumaPreviewConfig = document.getElementById("kuma-preview-config");
const kumaPreviewHeartbeat = document.getElementById("kuma-preview-heartbeat");
const kumaPollingRow = document.getElementById("kuma-polling-row");
const kumaPreviewPolling = document.getElementById("kuma-preview-polling");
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
        throw new Error(t("errors.invalid_server_response"));
    }
    if (!response.ok || result.ok === false) {
        throw new Error(result.error || `HTTP ${response.status}`);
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
        return t("settings.sound_spec_default");
    }
    if (spec.type === "silent") {
        return t("settings.sound_spec_silent");
    }
    if (spec.type === "pattern") {
        const found = availablePatterns.find((item) => item.path === spec.path);
        return found ? `Pattern: ${found.name} (${found.path})` : t("settings.sound_spec_pattern_missing", { path: spec.path });
    }
    if (spec.type === "midi") {
        const found = availableMidis.find((item) => item.path === spec.path);
        return found ? `MIDI: ${found.path}` : t("settings.sound_spec_midi_missing", { path: spec.path });
    }
    return t("alarms.sound_default_generic");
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
    baseGroup.label = t("alarms.sound_group_base");
    const optDefault = document.createElement("option");
    optDefault.value = "default:";
    optDefault.textContent = t("settings.sound_opt_default");
    const optSilent = document.createElement("option");
    optSilent.value = "silent:";
    optSilent.textContent = t("settings.sound_spec_silent");
    baseGroup.append(optDefault, optSilent);
    selectEl.append(baseGroup);

    const patGroup = document.createElement("optgroup");
    patGroup.label = t("alarms.sound_group_patterns");
    if (availablePatterns.length === 0) {
        const emptyPat = document.createElement("option");
        emptyPat.disabled = true;
        emptyPat.textContent = t("alarms.sound_no_patterns");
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
    midiGroup.label = t("alarms.sound_group_midi");
    if (availableMidis.length === 0) {
        const emptyMidi = document.createElement("option");
        emptyMidi.disabled = true;
        emptyMidi.textContent = t("alarms.sound_no_midis");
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
        missingOpt.textContent = t("settings.sound_opt_missing", { path: currentSpec.path });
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
        const hh = String(hour).padStart(2, "0");
        chip.textContent = hh;

        if (override) {
            if (override.type === "silent") {
                chip.classList.add("is-silent");
            } else {
                chip.classList.add("has-override");
            }
            chip.title = `${hh}:00 → ${describeSpec(override)}`;
        } else {
            chip.title = t("settings.hour_chip_default", { hour: hh });
        }

        if (!hourInDisplaySchedule(hour)) {
            chip.classList.add("off-schedule");
            chip.title += t("settings.hour_chip_off_schedule");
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
        empty.textContent = t("settings.overrides_empty");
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
            tag.textContent = t("settings.override_off_schedule_tag");
            desc.append(tag);
        }

        const actions = document.createElement("div");
        actions.className = "adv-override-actions";

        const editBtn = document.createElement("button");
        editBtn.type = "button";
        editBtn.className = "adv-btn";
        editBtn.textContent = t("common.edit");
        editBtn.addEventListener("click", () => openOverrideModal(hour));

        const delBtn = document.createElement("button");
        delBtn.type = "button";
        delBtn.className = "adv-btn danger";
        delBtn.textContent = t("common.remove");
        delBtn.addEventListener("click", () => {
            delete currentSounds.hourly_overrides[key];
            renderHoursGrid();
            renderOverridesList();
            setStatus(soundsStatus, t("common.unsaved_changes"));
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
        const suffix = currentSounds.hourly_overrides[String(h)] ? t("settings.override_hour_suffix") : "";
        opt.textContent = `${String(h).padStart(2, "0")}:00${suffix}`;
        overrideHour.append(opt);
    }

    const selectedHour = hour !== null ? hour : 19;
    overrideHour.value = String(selectedHour);
    const existing = currentSounds.hourly_overrides[String(selectedHour)];
    overrideTitle.textContent = existing
        ? t("settings.override_modal_edit", { hour: String(selectedHour).padStart(2, "0") })
        : t("settings.override_modal_new");
    populateSoundSelect(overrideSound, existing || { type: "default" });
    overrideRemove.hidden = !existing;
    updateOverrideScheduleNote();
    overrideModal.hidden = false;
}

function updateOverrideScheduleNote() {
    const h = Number(overrideHour.value);
    if (hourInDisplaySchedule(h)) {
        overrideScheduleNote.textContent = t("settings.override_note_on");
    } else {
        overrideScheduleNote.textContent = t("settings.override_note_off");
    }
}

function closeOverrideModal() {
    overrideModal.hidden = true;
}

async function testSpec(spec, eventName, statusEl) {
    try {
        const result = await postJson("/api/sounds/test", { spec, event: eventName });
        setStatus(statusEl, result.message || t("settings.test_started"), "ok");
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
            title.textContent = t("settings.file_warnings_title");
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
    setStatus(soundsStatus, t("common.saving"));
    try {
        const result = await postJson("/api/sounds/settings", payload);
        currentSounds = result.sounds;
        await loadSoundsSettings();
        setStatus(soundsStatus, t("settings.sounds_saved"), "ok");
    } catch (error) {
        setStatus(soundsStatus, error.message, "error");
    } finally {
        soundsSave.disabled = false;
    }
}

// --- Uptime Kuma ---

let savedKumaEnabled = false;
let lastKumaPolling = null;
let kumaSyncTimer = null;

function setKumaPollPreset(pollMode, pollIntervalSeconds) {
    if (!kumaPollPreset) return;
    if (pollMode !== "manual") {
        kumaPollPreset.value = "auto";
        return;
    }
    const val = String(Number(pollIntervalSeconds) || 30);
    if (!Array.from(kumaPollPreset.options).some((opt) => opt.value === val)) {
        const customOpt = document.createElement("option");
        customOpt.value = val;
        customOpt.textContent = t("settings.kuma_poll_custom", { seconds: val });
        kumaPollPreset.append(customOpt);
    }
    kumaPollPreset.value = val;
}

function readKumaPollPayload() {
    if (!kumaPollPreset || kumaPollPreset.value === "auto") {
        return { poll_mode: "auto", poll_interval_seconds: 30 };
    }
    return {
        poll_mode: "manual",
        poll_interval_seconds: Number(kumaPollPreset.value) || 30,
    };
}

function formatKumaPollingSummary(polling) {
    if (!polling || !polling.normal_seconds) return "";
    const vars = {
        normal: polling.normal_seconds,
        alert: polling.alert_seconds || Math.max(10, Math.floor(polling.normal_seconds / 2)),
        detected: polling.detected_refresh_seconds,
    };
    let text;
    if (polling.source === "manual") {
        text = t("settings.kuma_poll_summary_manual", vars);
    } else if (polling.source === "status_page") {
        text = t("settings.kuma_poll_summary_status_page", vars);
    } else if (polling.source === "status_page_clamped" && polling.detected_refresh_seconds != null) {
        text = t("settings.kuma_poll_summary_clamped", vars);
    } else {
        text = t("settings.kuma_poll_summary_default", vars);
    }
    if (polling.alert_active) {
        text += t("settings.kuma_poll_alert_badge", { active: polling.active_seconds || vars.alert });
    }
    return text;
}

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
        const summary = formatKumaPollingSummary(lastKumaPolling);
        if (kumaPollingRow && kumaPreviewPolling) {
            kumaPreviewPolling.textContent = summary;
            kumaPollingRow.hidden = !summary;
        }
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
        setKumaPollPreset(data.poll_mode || "auto", data.poll_interval_seconds || 30);
        lastKumaPolling = data.polling || null;
        updateKumaPreview();
        if (data.error) {
            setStatus(kumaStatus, data.error, "error");
        } else if (data.enabled && data.configured) {
            setStatus(kumaStatus, t("settings.kuma_status_active"), "ok");
        } else if (data.enabled && !data.configured) {
            setStatus(kumaStatus, t("settings.kuma_status_need_url"));
        } else {
            setStatus(kumaStatus, t("settings.kuma_status_disabled"));
        }
    } catch (error) {
        setStatus(kumaStatus, t("settings.kuma_load_error"), "error");
    }
}

async function saveKumaSettings(enabled) {
    const status_page_url = kumaStatusUrl.value.trim();
    if (enabled && !status_page_url) {
        setStatus(kumaStatus, t("settings.kuma_url_required"), "error");
        return;
    }
    const pollPayload = readKumaPollPayload();
    kumaSave.disabled = true;
    kumaDisable.disabled = true;
    setStatus(kumaStatus, t("common.saving"));
    try {
        const result = await postJson(kumaApi, {
            enabled,
            status_page_url,
            ...pollPayload,
        });
        const data = result.uptime_kuma || {};
        savedKumaEnabled = Boolean(data.enabled);
        kumaEnabled.checked = savedKumaEnabled;
        kumaStatusUrl.value = data.status_page_url || "";
        setKumaPollPreset(data.poll_mode || "auto", data.poll_interval_seconds || 30);
        lastKumaPolling = data.polling || null;
        updateKumaPreview();
        if (data.enabled && data.configured) {
            setStatus(kumaStatus, t("settings.kuma_saved"), "ok");
            if (
                data.poll_mode !== "manual"
                && (!data.polling || data.polling.detected_refresh_seconds == null)
            ) {
                clearTimeout(kumaSyncTimer);
                kumaSyncTimer = window.setTimeout(loadKumaSettings, 6000);
            }
        } else {
            setStatus(kumaStatus, t("settings.kuma_disabled"), "ok");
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
        setStatus(audioStatus, audio.enabled ? t("settings.audio_status_active") : t("settings.audio_status_disabled"));
    } catch (error) {
        setStatus(audioStatus, t("settings.audio_load_error"), "error");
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
    setStatus(audioStatus, t("common.saving"));
    try {
        await postJson(audioApi, payload);
        setStatus(audioStatus, t("settings.audio_saved"), "ok");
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
        btSummary.textContent = t("settings.bt_no_adapter");
    } else if (data.output_mode === "buzzer") {
        btSummary.textContent = selected
            ? t("settings.bt_buzzer_only_saved", { name: selected.name, mac: selected.mac })
            : t("settings.bt_buzzer_only_none");
    } else if (selected) {
        const stateLabel = selected.a2dp_ready
            ? t("settings.bt_state_a2dp")
            : (selected.connected ? t("settings.bt_state_connected") : t("settings.bt_state_disconnected"));
        btSummary.textContent = t("settings.bt_active_summary", {
            name: selected.name,
            mac: selected.mac,
            state: stateLabel,
        });
    } else {
        btSummary.textContent = t("settings.bt_none_selected");
    }

    btPairedList.replaceChildren();
    if (!controller.available) {
        const empty = document.createElement("p");
        empty.className = "adv-empty";
        empty.textContent = t("settings.bt_unavailable");
        btPairedList.append(empty);
        return;
    }

    if (paired.length === 0) {
        const empty = document.createElement("p");
        empty.className = "adv-empty";
        empty.textContent = t("settings.bt_no_paired");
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

        if (dev.selected) meta.append(createBadge(t("settings.bt_badge_active"), "is-primary"));
        if (dev.is_audio) {
            meta.append(createBadge(t("settings.bt_badge_audio")));
        } else {
            meta.append(createBadge(t("settings.bt_badge_other")));
        }
        if (dev.a2dp_ready) {
            meta.append(createBadge(t("settings.bt_badge_a2dp"), "is-good"));
        } else if (dev.connected) {
            meta.append(createBadge(t("settings.bt_badge_connected"), "is-good"));
        } else {
            meta.append(createBadge(t("settings.bt_badge_disconnected")));
        }

        info.append(nameEl, meta);

        const actions = document.createElement("div");
        actions.className = "adv-bt-actions";

        if (!dev.selected && dev.is_audio) {
            const selectBtn = document.createElement("button");
            selectBtn.type = "button";
            selectBtn.className = "adv-btn primary";
            selectBtn.textContent = t("settings.bt_btn_select");
            selectBtn.addEventListener("click", () => runBluetoothAction("select", dev.mac, t("settings.bt_selecting", { name: dev.name })));
            actions.append(selectBtn);
        }

        const connBtn = document.createElement("button");
        connBtn.type = "button";
        connBtn.className = "adv-btn";
        if (dev.connected) {
            connBtn.textContent = t("settings.bt_btn_disconnect");
            connBtn.addEventListener("click", () => runBluetoothAction("disconnect", dev.mac, t("settings.bt_disconnecting", { name: dev.name })));
        } else {
            connBtn.textContent = t("settings.bt_btn_connect");
            connBtn.addEventListener("click", () => runBluetoothAction("connect", dev.mac, t("settings.bt_connecting", { name: dev.name })));
        }
        actions.append(connBtn);

        const rmBtn = document.createElement("button");
        rmBtn.type = "button";
        rmBtn.className = "adv-btn danger";
        rmBtn.textContent = t("common.remove");
        rmBtn.addEventListener("click", () => {
            const extra = dev.is_audio ? "" : t("settings.bt_remove_non_audio_warn");
            if (!window.confirm(t("settings.bt_remove_confirm", { name: dev.name, mac: dev.mac, extra }))) {
                return;
            }
            runBluetoothAction("remove", dev.mac, t("settings.bt_removing", { name: dev.name }));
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
        empty.textContent = t("settings.bt_scan_empty");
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
        if (dev.is_audio) meta.append(createBadge(t("settings.bt_badge_audio"), "is-primary"));

        info.append(nameEl, meta);

        const actions = document.createElement("div");
        actions.className = "adv-bt-actions";
        const pairBtn = document.createElement("button");
        pairBtn.type = "button";
        pairBtn.className = "adv-btn primary";
        pairBtn.textContent = t("settings.bt_btn_pair");
        pairBtn.addEventListener("click", () => runBluetoothAction("pair", dev.mac, t("settings.bt_pairing", { name: dev.name || dev.mac })));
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
        btSummary.textContent = t("settings.bt_load_error");
        setStatus(btStatus, error.message, "error");
    }
}

async function runBluetoothScan() {
    if (btBusy) return;
    setBluetoothBusy(true);
    setStatus(btStatus, t("settings.bt_scanning"));
    try {
        const data = await postJson(`${bluetoothApi}/scan`, { duration: 10 });
        renderBluetoothScanResults(data.devices || []);
        setStatus(btStatus, t("settings.bt_scan_done"), "ok");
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
        setStatus(btStatus, data.message || t("common.operation_completed"), "ok");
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
            customOpt.textContent = t("settings.ss_min_n", { minutes: timeoutVal });
            ssTimeout.append(customOpt);
        }
        ssTimeout.value = timeoutVal;
        ssShowSeconds.checked = Boolean(ss.show_seconds);
        ssShowDate.checked = ss.show_date !== false;
        ssShowWeather.checked = ss.show_weather !== false;
        setStatus(
            ssStatus,
            ss.enabled
                ? t("settings.ss_status_active", { minutes: timeoutVal })
                : t("settings.ss_status_disabled")
        );
    } catch {
        setStatus(ssStatus, t("settings.ss_load_error"), "error");
    }
}

async function saveScreensaverSettings() {
    const payload = currentScreensaverPayload();
    ssSave.disabled = true;
    setStatus(ssStatus, t("common.saving"));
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
                ? t("settings.ss_status_saved", { minutes: saved.timeout_minutes })
                : t("settings.ss_status_disabled"),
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
        weatherSelectedBox.textContent = t("settings.weather_none_selected_hint");
        weatherDisable.disabled = !savedWeatherEnabled;
        return;
    }
    const label = selectedWeatherLocation.label || selectedWeatherLocation.name;
    const coords = `${Number(selectedWeatherLocation.latitude).toFixed(4)}, ${Number(selectedWeatherLocation.longitude).toFixed(4)}`;
    const sunPart = sun && sun.sunrise_hm && sun.sunset_hm
        ? t("settings.weather_sun_part", { sunrise: sun.sunrise_hm, sunset: sun.sunset_hm })
        : "";
    weatherSelectedBox.textContent = t("settings.weather_selected_box", { label, coords, sun: sunPart });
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
            setStatus(weatherStatus, t("settings.weather_status_active"), "ok");
        } else if (w.has_location) {
            setStatus(weatherStatus, t("settings.weather_status_disabled_kept"));
        } else {
            setStatus(weatherStatus, t("settings.weather_status_unconfigured"));
        }
    } catch {
        setStatus(weatherStatus, t("settings.weather_load_error"), "error");
    }
}

async function searchWeatherLocations() {
    const query = weatherSearchInput.value.trim();
    if (query.length < 2) {
        setStatus(weatherStatus, t("settings.weather_search_min"), "error");
        return;
    }
    weatherSearchBtn.disabled = true;
    setStatus(weatherStatus, t("settings.weather_searching", { query }));
    try {
        const data = await apiRequest(`${weatherApi}/search?q=${encodeURIComponent(query)}`);
        const results = Array.isArray(data.results) ? data.results : [];
        weatherSearchResults.replaceChildren();

        if (results.length === 0) {
            const empty = document.createElement("p");
            empty.className = "adv-empty";
            empty.textContent = t("settings.weather_no_results");
            weatherSearchResults.append(empty);
            weatherSearchResults.hidden = false;
            setStatus(weatherStatus, t("settings.weather_no_results_status"));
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
                setStatus(weatherStatus, t("settings.weather_selected_prompt"));
            });
            weatherSearchResults.append(btn);
        });

        weatherSearchResults.hidden = false;
        setStatus(weatherStatus, t("settings.weather_found_count", { count: results.length }), "ok");
    } catch (error) {
        setStatus(weatherStatus, error.message, "error");
    } finally {
        weatherSearchBtn.disabled = false;
    }
}

async function saveWeatherSettings(enabled) {
    if (enabled && (!selectedWeatherLocation || !selectedWeatherLocation.name)) {
        setStatus(weatherStatus, t("settings.weather_select_first"), "error");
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
    setStatus(weatherStatus, t("common.saving"));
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
            setStatus(weatherStatus, t("settings.weather_saved"), "ok");
        } else {
            setStatus(weatherStatus, t("settings.weather_disabled"), "ok");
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
        const phase = effective === "light" ? t("settings.theme_phase_day") : t("settings.theme_phase_night");
        const times = info.sun.sunrise_hm && info.sun.sunset_hm
            ? t("settings.theme_sun_times", { sunrise: info.sun.sunrise_hm, sunset: info.sun.sunset_hm })
            : "";
        const sourceNote = info.sun.configured
            ? times
            : t("settings.theme_sun_fallback", { times });
        themeSunNote.textContent = t("settings.theme_auto_active", { phase, source: sourceNote });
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
        brightnessValue.textContent = t("common.unavailable");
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
        setStatus(displayStatus, t("settings.display_load_error"), "error");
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
    const networkDot = document.getElementById("network-dot");
    const networkLabel = document.getElementById("network-label");
    if (!updatedAt && !networkDot) return;
    try {
        const response = await fetch("/data.json?t=" + Date.now(), { cache: "no-store" });
        if (!response.ok) throw new Error();
        const data = await response.json();
        const network = data.network || {};
        if (networkDot) {
            networkDot.classList.toggle("offline", !network.online);
        }
        if (networkLabel) {
            networkLabel.textContent = t("header.network");
            networkLabel.title = i18n
                ? i18n.networkLabel(network)
                : (network.online ? "ONLINE" : "OFFLINE");
        }
        if (updatedAt) {
            updatedAt.textContent = data.updated_at
                ? t("common.updated_at", { time: i18n ? i18n.formatTime(data.updated_at) : new Date(data.updated_at).toLocaleTimeString() })
                : t("common.data_updated");
        }
    } catch {
        if (networkDot) networkDot.classList.add("offline");
        if (networkLabel) {
            networkLabel.textContent = t("header.network");
            networkLabel.title = t("common.data_unavailable");
        }
        if (updatedAt) updatedAt.textContent = t("common.update_error");
    }
}

// Event listener
themeModeSelect.value = localStorage.getItem("wallclock-theme-mode") || document.documentElement.dataset.theme;
clockSizeSelect.value = localStorage.getItem("wallclock-clock-size") || "large";

if (languageSelect && i18n) {
    i18n.populateLanguageSelect(languageSelect);
    languageSelect.addEventListener("change", async (event) => {
        const code = event.target.value;
        try {
            await i18n.setLanguage(code);
            setStatus(displayStatus, t("settings.language_saved"), "ok");
        } catch (error) {
            languageSelect.value = i18n.code;
            setStatus(displayStatus, error.message, "error");
        }
    });
}

window.addEventListener("wallclock-language-changed", () => {
    if (languageSelect && i18n) languageSelect.value = i18n.code;
    Promise.allSettled([
        loadThemeSettings(),
        loadScreensaverSettings(),
        loadWeatherSettings(),
        loadKumaSettings(),
        loadAudioSettings(),
        loadBluetoothStatus(),
        loadSoundsSettings(),
        updateTimestamp(),
    ]);
});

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
    setStatus(weatherStatus, t("common.unsaved_changes"));
});
weatherSave.addEventListener("click", () => saveWeatherSettings(weatherEnabled.checked));
weatherDisable.addEventListener("click", () => saveWeatherSettings(false));

[ssEnabled, ssTimeout, ssShowSeconds, ssShowDate, ssShowWeather].forEach((el) => {
    el.addEventListener("change", () => setStatus(ssStatus, t("common.unsaved_changes")));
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
        brightnessValue.textContent = t("common.error");
    }
});

displayAlways.addEventListener("change", updateDisplayModeUI);
displaySchedule.addEventListener("change", updateDisplayModeUI);

kumaEnabled.addEventListener("change", () => {
    updateKumaPreview();
    setStatus(kumaStatus, t("common.unsaved_changes"));
});
kumaStatusUrl.addEventListener("input", () => {
    updateKumaPreview();
    setStatus(kumaStatus, t("common.unsaved_changes"));
});
if (kumaPollPreset) {
    kumaPollPreset.addEventListener("change", () => {
        setStatus(kumaStatus, t("common.unsaved_changes"));
    });
}
kumaSave.addEventListener("click", () => saveKumaSettings(kumaEnabled.checked));
kumaDisable.addEventListener("click", () => saveKumaSettings(false));

[audioEnabled, audioHourly, audioPending, audioDown, audioOutputMode].forEach((el) => {
    el.addEventListener("change", () => setStatus(audioStatus, t("common.unsaved_changes")));
});
[audioVolume, audioMidiGain].forEach((el) => {
    el.addEventListener("input", () => {
        updateAudioSliderLabels();
        setStatus(audioStatus, t("common.unsaved_changes"));
    });
});
audioSave.addEventListener("click", saveAudioSettings);

btRefresh.addEventListener("click", async () => {
    if (btBusy) return;
    setBluetoothBusy(true);
    setStatus(btStatus, t("settings.bt_refreshing"));
    try {
        await loadBluetoothStatus();
        setStatus(btStatus, t("settings.bt_refreshed"), "ok");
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
        setStatus(displayStatus, t("settings.display_diff_times"), "error");
        return;
    }
    displaySave.disabled = true;
    setStatus(displayStatus, t("common.saving"));
    try {
        const result = await postJson(displayApi, { mode, on_time, off_time });
        currentDisplay = result.display;
        setStatus(displayStatus, t("settings.display_saved"), "ok");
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
        setStatus(soundsStatus, t("common.unsaved_changes"));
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
    setStatus(soundsStatus, t("common.unsaved_changes"));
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
    setStatus(soundsStatus, t("common.unsaved_changes"));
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
