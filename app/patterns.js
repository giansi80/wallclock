"use strict";

document.documentElement.dataset.theme =
    localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const patternsList = document.getElementById("patterns-list");
const patternsMessage = document.getElementById("patterns-message");
const patternsStop = document.getElementById("patterns-stop");
const patternsPlaybackStatus = document.getElementById("patterns-playback-status");
const patternsSpeakerWarning = document.getElementById("patterns-speaker-warning");
const patternsLoopCheckbox = document.getElementById("patterns-loop");
const patternsNew = document.getElementById("patterns-new");
const patternsRefresh = document.getElementById("patterns-refresh");
const patternsUpload = document.getElementById("patterns-upload");
const patternsFileInput = document.getElementById("patterns-file-input");

// Elementi editor modale
const editorModal = document.getElementById("pattern-editor-modal");
const editorTitle = document.getElementById("pattern-editor-title");
const editorFilename = document.getElementById("pattern-editor-filename");
const editorText = document.getElementById("pattern-editor-text");
const editorStatus = document.getElementById("pattern-editor-status");
const editorClose = document.getElementById("pattern-editor-close");
const editorCancel = document.getElementById("pattern-editor-cancel");
const editorValidate = document.getElementById("pattern-editor-validate");
const editorSave = document.getElementById("pattern-editor-save");

let bluetoothAvailable = true;
let btButtons = [];
let editorMode = "new"; // "new" | "edit"

const NEW_PATTERN_TEMPLATE = [
    "# Nuovo pattern WallClock",
    "name = Nuovo pattern",
    "description = ",
    "",
    "2000Hz 120ms",
    "REST 80ms",
    "2500Hz 120ms",
    ""
].join("\n");

function showMessage(message, isError = false) {
    patternsMessage.textContent = message;
    patternsMessage.style.color = isError ? "#e58b8b" : "";
}

function setEditorStatus(message, kind = "") {
    editorStatus.textContent = message;
    editorStatus.className = "pattern-editor-status";
    if (kind === "error") {
        editorStatus.classList.add("is-error");
    } else if (kind === "ok") {
        editorStatus.classList.add("is-ok");
    }
}

async function apiRequest(url, options = {}) {
    const response = await fetch(url, {
        cache: "no-store",
        ...options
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
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(payload)
    });
}

function formatDuration(ms) {
    if (typeof ms !== "number" || !Number.isFinite(ms)) {
        return "-";
    }
    if (ms < 1000) {
        return `${ms} ms`;
    }
    return `${(ms / 1000).toFixed(2).replace(".", ",")} s`;
}

function updateBluetoothButtons() {
    btButtons.forEach((button) => {
        button.disabled = !bluetoothAvailable;
        button.title = bluetoothAvailable
            ? "Riproduci su speaker Bluetooth"
            : "Speaker Bluetooth non disponibile";
    });
}

async function updateTimestamp() {
    const updatedAt = document.getElementById("updated-at");

    if (!updatedAt) {
        return;
    }

    try {
        const response = await fetch("/data.json", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Dati non disponibili");
        }

        const data = await response.json();

        updatedAt.textContent = data.updated_at
            ? `Aggiornato alle ${new Date(data.updated_at).toLocaleTimeString("it-IT")}`
            : "Dati aggiornati";
    } catch {
        updatedAt.textContent = "Errore aggiornamento";
    }
}

function createBadge(text) {
    const badge = document.createElement("span");
    badge.className = "pattern-badge";
    badge.textContent = text;
    return badge;
}

function renderPatterns(patterns) {
    patternsList.replaceChildren();
    btButtons = [];

    if (!patterns || patterns.length === 0) {
        const empty = document.createElement("p");
        empty.className = "patterns-empty";
        empty.textContent = "Nessun pattern .txt presente in audio/media/patterns/.";
        patternsList.append(empty);
        return;
    }

    patterns.forEach((pattern) => {
        const row = document.createElement("div");
        row.className = pattern.valid
            ? "patterns-row"
            : "patterns-row patterns-row-invalid";

        const info = document.createElement("div");
        info.className = "patterns-row-info";

        const name = document.createElement("div");
        name.className = "patterns-row-name";
        name.append(pattern.name || pattern.filename);

        if (pattern.valid) {
            if (pattern.bpm) {
                name.append(createBadge(`${pattern.bpm} BPM`));
            }
            if (pattern.repeat > 1) {
                name.append(createBadge(`×${pattern.repeat}`));
            }
            if (pattern.has_chords) {
                name.append(createBadge("Accordi"));
            }
            if (pattern.has_effects) {
                name.append(createBadge("SWEEP"));
            }
        }
        info.append(name);

        if (pattern.description) {
            const desc = document.createElement("div");
            desc.className = "patterns-row-desc";
            desc.textContent = pattern.description;
            info.append(desc);
        }

        const fileLabel = document.createElement("div");
        fileLabel.className = "patterns-row-file";
        fileLabel.textContent = pattern.filename;
        info.append(fileLabel);

        if (!pattern.valid && pattern.error) {
            const err = document.createElement("div");
            err.className = "patterns-row-error";
            err.textContent = `File non valido: ${pattern.error}`;
            info.append(err);
        } else if (Array.isArray(pattern.warnings) && pattern.warnings.length > 0) {
            const warn = document.createElement("div");
            warn.className = "patterns-row-warning";
            warn.textContent = `Nota: ${pattern.warnings.join(" ")}`;
            info.append(warn);
        }

        const meta = document.createElement("div");
        meta.className = "patterns-row-meta";
        if (pattern.valid) {
            const dur = document.createElement("div");
            dur.textContent = `Durata: ${formatDuration(pattern.total_duration_ms)}`;
            const count = document.createElement("div");
            count.textContent = `${pattern.tone_count} toni (${pattern.step_count} istr.)`;
            meta.append(dur, count);
        } else {
            meta.textContent = "Non valido";
        }

        const actions = document.createElement("div");
        actions.className = "patterns-row-actions";

        if (pattern.valid) {
            const playBuzzer = document.createElement("button");
            playBuzzer.type = "button";
            playBuzzer.className = "patterns-play-buzzer";
            playBuzzer.textContent = "BUZZER";
            playBuzzer.title = "Riproduci sul buzzer passivo GPIO18";
            playBuzzer.addEventListener("click", () => {
                playPattern(pattern.filename, "buzzer");
            });

            const playBt = document.createElement("button");
            playBt.type = "button";
            playBt.className = "patterns-play-bt";
            playBt.textContent = "BT";
            playBt.addEventListener("click", () => {
                playPattern(pattern.filename, "bluetooth");
            });
            btButtons.push(playBt);

            actions.append(playBuzzer, playBt);
        }

        const edit = document.createElement("button");
        edit.type = "button";
        edit.textContent = "MODIFICA";
        edit.addEventListener("click", () => {
            openEditModal(pattern.filename);
        });

        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "patterns-delete";
        remove.textContent = "ELIMINA";
        remove.addEventListener("click", () => {
            deletePattern(pattern.filename, pattern.name || pattern.filename);
        });

        actions.append(edit, remove);

        row.append(info, meta, actions);
        patternsList.append(row);
    });

    updateBluetoothButtons();
}

async function loadPatterns(clearMessage = false) {
    patternsList.replaceChildren();

    const loading = document.createElement("p");
    loading.className = "patterns-loading";
    loading.textContent = "Caricamento patterns...";
    patternsList.append(loading);

    try {
        const result = await apiRequest("/api/patterns");
        renderPatterns(result.patterns);
        if (clearMessage) {
            showMessage("");
        }
    } catch (error) {
        patternsList.replaceChildren();

        const message = document.createElement("p");
        message.className = "patterns-empty";
        message.textContent = error.message;
        patternsList.append(message);

        showMessage("Impossibile caricare i pattern.", true);
    }
}

async function playPattern(filename, output) {
    const loop = Boolean(patternsLoopCheckbox && patternsLoopCheckbox.checked);
    try {
        const result = await postJson("/api/patterns/play", { filename, output, loop });
        showMessage(result.message || `Riproduzione avviata (${output}).`);
        await refreshPlaybackStatus();
    } catch (error) {
        showMessage(error.message, true);
        await refreshPlaybackStatus();
    }
}

async function deletePattern(filename, displayName) {
    if (!confirm(`Vuoi eliminare il pattern "${displayName}" (${filename})?`)) {
        return;
    }

    try {
        await postJson("/api/patterns/delete", { filename });
        showMessage(`Pattern "${filename}" eliminato.`);
        await loadPatterns(false);
    } catch (error) {
        showMessage(error.message, true);
    }
}

async function uploadFiles(files) {
    if (!files || files.length === 0) {
        return;
    }

    let uploaded = 0;
    const errors = [];

    patternsUpload.disabled = true;

    for (const file of files) {
        try {
            await apiRequest("/api/patterns/upload", {
                method: "POST",
                headers: {
                    "Content-Type": "application/octet-stream",
                    "X-Pattern-Filename": encodeURIComponent(file.name)
                },
                body: file
            });
            uploaded++;
        } catch (error) {
            errors.push(`${file.name}: ${error.message}`);
        }
    }

    patternsUpload.disabled = false;
    patternsFileInput.value = "";

    await loadPatterns(false);

    if (errors.length === 0) {
        showMessage(`${uploaded} pattern caricati correttamente.`);
    } else {
        showMessage(
            `${uploaded} file caricati; ${errors.length} errori: ${errors.join(" | ")}`,
            true
        );
    }
}

async function refreshSpeakerAvailability() {
    try {
        const status = await apiRequest("/api/patterns/availability");
        bluetoothAvailable = Boolean(status.available);
    } catch {
        bluetoothAvailable = false;
    }

    patternsSpeakerWarning.hidden = bluetoothAvailable;
    updateBluetoothButtons();
}

async function refreshPlaybackStatus() {
    try {
        const status = await apiRequest("/api/patterns/status");

        if (status.alerts.length > 0) {
            patternsPlaybackStatus.textContent =
                `Allarme Uptime Kuma: ${status.alerts.join(", ").toUpperCase()}`;
        } else if (status.playing === "pattern") {
            const outLabel = status.output === "buzzer"
                ? "Buzzer"
                : status.output === "bluetooth"
                    ? "Bluetooth"
                    : "";
            const loopLabel = status.loop ? " · LOOP" : "";
            const suffix = outLabel ? ` (${outLabel}${loopLabel})` : "";
            patternsPlaybackStatus.textContent =
                `Pattern in riproduzione${suffix}`;
        } else if (status.playing === "midi") {
            patternsPlaybackStatus.textContent = "MIDI in riproduzione";
        } else if (status.playing === "hourly") {
            patternsPlaybackStatus.textContent = "Segnale orario";
        } else {
            patternsPlaybackStatus.textContent = "Nessuna riproduzione";
        }

        patternsStop.disabled = !["pattern", "midi", "hourly"].includes(status.playing);
    } catch {
        patternsPlaybackStatus.textContent = "Gestore audio non raggiungibile";
        patternsStop.disabled = true;
    }
}

async function stopPlayback() {
    try {
        const result = await postJson("/api/patterns/stop");
        showMessage(result.message || "Richiesta di arresto inviata.");
        await refreshPlaybackStatus();
    } catch (error) {
        showMessage(error.message, true);
    }
}

// --- Editor modale touch ---

function openNewModal() {
    editorMode = "new";
    editorTitle.textContent = "Nuovo pattern";
    editorFilename.value = "";
    editorFilename.disabled = false;
    editorText.value = NEW_PATTERN_TEMPLATE;
    setEditorStatus("Inserisci un nome file (.txt), modifica il testo e premi Salva.");
    editorModal.hidden = false;
    editorFilename.focus();
}

async function openEditModal(filename) {
    try {
        const query = new URLSearchParams({ filename });
        const result = await apiRequest(`/api/patterns/content?${query}`);

        editorMode = "edit";
        editorTitle.textContent = "Modifica pattern";
        editorFilename.value = result.filename;
        editorFilename.disabled = true;
        editorText.value = result.content;

        if (result.valid) {
            const warn = Array.isArray(result.warnings) && result.warnings.length > 0
                ? ` · ${result.warnings.join(" ")}`
                : "";
            setEditorStatus(
                `Valido: ${result.tone_count} toni, ${formatDuration(result.total_duration_ms)}${warn}`,
                "ok"
            );
        } else {
            setEditorStatus(`Errore attuale: ${result.error}`, "error");
        }

        editorModal.hidden = false;
        editorText.focus();
    } catch (error) {
        showMessage(error.message, true);
    }
}

function closeEditorModal() {
    editorModal.hidden = true;
}

function insertSnippet(text) {
    const start = editorText.selectionStart ?? editorText.value.length;
    const end = editorText.selectionEnd ?? editorText.value.length;
    const value = editorText.value;
    editorText.value = value.slice(0, start) + text + value.slice(end);
    const cursor = start + text.length;
    editorText.selectionStart = cursor;
    editorText.selectionEnd = cursor;
    editorText.focus();
}

async function validateEditorText() {
    setEditorStatus("Verifica in corso...");
    try {
        const result = await postJson("/api/patterns/validate", {
            content: editorText.value
        });
        const warn = Array.isArray(result.warnings) && result.warnings.length > 0
            ? ` · ${result.warnings.join(" ")}`
            : "";
        setEditorStatus(
            `OK: "${result.name}", ${result.tone_count} toni, ${formatDuration(result.total_duration_ms)}${warn}`,
            "ok"
        );
        return true;
    } catch (error) {
        setEditorStatus(error.message, "error");
        return false;
    }
}

async function saveEditorPattern() {
    let filename = editorFilename.value.trim();
    if (!filename) {
        setEditorStatus("Inserire un nome file (es. sirena.txt).", "error");
        editorFilename.focus();
        return;
    }
    if (!filename.toLowerCase().endsWith(".txt")) {
        filename += ".txt";
        editorFilename.value = filename;
    }

    editorSave.disabled = true;
    try {
        const result = await postJson("/api/patterns/save", {
            filename,
            content: editorText.value,
            overwrite: editorMode === "edit"
        });
        closeEditorModal();
        showMessage(`Pattern "${result.filename}" salvato correttamente.`);
        await loadPatterns(false);
    } catch (error) {
        setEditorStatus(error.message, "error");
    } finally {
        editorSave.disabled = false;
    }
}

editorModal.querySelectorAll("[data-insert]").forEach((button) => {
    button.addEventListener("click", () => {
        insertSnippet(button.dataset.insert);
    });
});

editorClose.addEventListener("click", closeEditorModal);
editorCancel.addEventListener("click", closeEditorModal);
editorValidate.addEventListener("click", validateEditorText);
editorSave.addEventListener("click", saveEditorPattern);

editorModal.addEventListener("click", (event) => {
    if (event.target === editorModal) {
        closeEditorModal();
    }
});

document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !editorModal.hidden) {
        closeEditorModal();
    }
});

patternsNew.addEventListener("click", openNewModal);

patternsRefresh.addEventListener("click", () => {
    loadPatterns(true);
});

patternsUpload.addEventListener("click", () => {
    patternsFileInput.click();
});

patternsFileInput.addEventListener("change", () => {
    uploadFiles(Array.from(patternsFileInput.files));
});

patternsStop.addEventListener("click", stopPlayback);

async function initializePatternsPage() {
    await loadPatterns(true);
    await refreshPlaybackStatus();
    await refreshSpeakerAvailability();
    await updateTimestamp();

    window.setInterval(updateTimestamp, 5000);
    window.setInterval(() => {
        refreshPlaybackStatus();
        refreshSpeakerAvailability();
    }, 3000);
}

initializePatternsPage();
