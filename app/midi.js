"use strict";

document.documentElement.dataset.theme =
    localStorage.getItem('wallclock-theme') === 'light' ? 'light' : 'dark';

const i18n = window.WallClockI18n;
const t = (key, vars) => (i18n ? i18n.t(key, vars) : key);

const midiList = document.getElementById("midi-list");
const midiBreadcrumb = document.getElementById("midi-breadcrumb");
const midiMessage = document.getElementById("midi-message");
const midiStop = document.getElementById("midi-stop");
const midiPlaybackStatus = document.getElementById("midi-playback-status");
const midiSpeakerWarning = document.getElementById("midi-speaker-warning");
const midiNewFolder = document.getElementById("midi-new-folder");
const midiUpload = document.getElementById("midi-upload");
const midiFileInput = document.getElementById("midi-file-input");

let currentFolder = "";
let statusTimer = null;

function showMessage(message, isError = false) {
    midiMessage.textContent = message;
    midiMessage.style.color = isError ? "#e58b8b" : "";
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
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify(payload)
    });
}

async function updateTimestamp() {
    const updatedAt = document.getElementById("updated-at");
    const networkDot = document.getElementById("network-dot");
    const networkLabel = document.getElementById("network-label");

    if (!updatedAt && !networkDot) {
        return;
    }

    try {
        const response = await fetch("/data.json?t=" + Date.now(), {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Dati non disponibili");
        }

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
    } catch (error) {
        if (networkDot) networkDot.classList.add("offline");
        if (networkLabel) {
            networkLabel.textContent = t("header.network");
            networkLabel.title = t("common.data_unavailable");
        }
        if (updatedAt) updatedAt.textContent = t("common.update_error");
    }
}

function renderBreadcrumbs(items) {
    midiBreadcrumb.replaceChildren();

    items.forEach((item, index) => {
        if (index > 0) {
            const separator = document.createElement("span");
            separator.textContent = "›";
            separator.setAttribute("aria-hidden", "true");
            midiBreadcrumb.append(separator);
        }

        const button = document.createElement("button");
        button.type = "button";
        button.textContent = item.name;
        button.dataset.folder = item.path;
        button.disabled = index === items.length - 1;
        button.addEventListener("click", () => {
            loadFolder(item.path);
        });

        midiBreadcrumb.append(button);
    });
}

function renderEntries(entries) {
    midiList.replaceChildren();

    if (entries.length === 0) {
        const empty = document.createElement("p");
        empty.className = "midi-empty";
        empty.textContent = t("midi.empty_folder");
        midiList.append(empty);
        return;
    }

    entries.forEach((entry) => {
        const row = document.createElement("div");
        row.className = "midi-row";

        const name = document.createElement("div");
        name.className = "midi-row-name";
        name.textContent = entry.name;

        const type = document.createElement("div");
        type.textContent = entry.type === "folder" ? t("midi.type_folder") : t("midi.type_file");

        const actions = document.createElement("div");
        actions.className = "midi-row-actions";

        if (entry.type === "folder") {
            const open = document.createElement("button");
            open.type = "button";
            open.textContent = t("midi.btn_open");
            open.addEventListener("click", () => {
                loadFolder(entry.path);
            });

            const remove = document.createElement("button");
            remove.type = "button";
            remove.className = "midi-delete";
            remove.textContent = t("midi.btn_delete");
            remove.addEventListener("click", () => {
                deleteFolder(entry.path, entry.name);
            });

            actions.append(open, remove);
        } else {
            const play = document.createElement("button");
            play.type = "button";
            play.textContent = t("midi.btn_play");
            play.addEventListener("click", () => {
                playMidi(entry.path);
            });

            const remove = document.createElement("button");
            remove.type = "button";
            remove.className = "midi-delete";
            remove.textContent = t("midi.btn_delete");
            remove.addEventListener("click", () => {
                deleteMidi(entry.path, entry.name);
            });

            actions.append(play, remove);
        }

        row.append(name, type, actions);
        midiList.append(row);
    });
}

async function loadFolder(folder = "") {
    midiList.replaceChildren();

    const loading = document.createElement("p");
    loading.className = "midi-loading";
    loading.textContent = t("midi.loading");
    midiList.append(loading);

    try {
        const query = new URLSearchParams({ folder });
        const result = await apiRequest(`/api/midi?${query}`);

        currentFolder = result.folder;
        renderBreadcrumbs(result.breadcrumbs);
        renderEntries(result.entries);
        showMessage("");
    } catch (error) {
        midiList.replaceChildren();

        const message = document.createElement("p");
        message.className = "midi-empty";
        message.textContent = error.message;
        midiList.append(message);

        showMessage(t("midi.load_error"), true);
    }
}

async function playMidi(filename) {
    try {
        const result = await postJson("/api/midi/play", { filename });
        showMessage(result.message || t("midi.play_started"));
        await refreshPlaybackStatus();
    } catch (error) {
        showMessage(error.message, true);
        await refreshPlaybackStatus();
    }
}

async function deleteMidi(filename, name) {
    if (!confirm(t("midi.delete_file_confirm", { name }))) {
        return;
    }

    try {
        await postJson("/api/midi/delete", { filename });
        showMessage(t("midi.file_deleted", { name }));
        await loadFolder(currentFolder);
    } catch (error) {
        showMessage(error.message, true);
    }
}

async function deleteFolder(folder, name) {
    if (!confirm(t("midi.delete_folder_confirm", { name }))) {
        return;
    }

    try {
        await postJson("/api/midi/delete-folder", { folder });
        showMessage(t("midi.folder_deleted", { name }));
        await loadFolder(currentFolder);
    } catch (error) {
        showMessage(error.message, true);
    }
}

async function createFolder() {
    const name = prompt(t("midi.new_folder_prompt"));

    if (name === null) {
        return;
    }

    if (!name.trim()) {
        showMessage(t("midi.folder_name_empty"), true);
        return;
    }

    try {
        await postJson("/api/midi/folder", {
            folder: currentFolder,
            name: name.trim()
        });

        showMessage(t("midi.folder_created", { name: name.trim() }));
        await loadFolder(currentFolder);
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

    midiUpload.disabled = true;

    for (const file of files) {
        try {
            const query = new URLSearchParams({
                folder: currentFolder
            });

            const response = await apiRequest(
                `/api/midi/upload?${query}`,
                {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/octet-stream",
                        "X-MIDI-Filename": encodeURIComponent(file.name)
                    },
                    body: file
                }
            );

            uploaded++;
        } catch (error) {
            errors.push(`${file.name}: ${error.message}`);
        }
    }

    midiUpload.disabled = false;
    midiFileInput.value = "";

    await loadFolder(currentFolder);

    if (errors.length === 0) {
        showMessage(t("midi.upload_ok", { count: uploaded }));
    } else {
        showMessage(
            t("midi.upload_partial", { uploaded, errors: errors.length, details: errors.join(" | ") }),
            true
        );
    }
}

async function refreshSpeakerAvailability() {
    try {
        const status = await apiRequest("/api/midi/availability");
        midiSpeakerWarning.hidden = status.available;
    } catch (error) {
        midiSpeakerWarning.hidden = false;
    }
}

async function refreshPlaybackStatus() {
    try {
        const status = await apiRequest("/api/midi/status");

        if (status.alerts.length > 0) {
            midiPlaybackStatus.textContent =
                t("midi.playback_alert", { alerts: status.alerts.join(", ").toUpperCase() });
        } else if (status.playing === "midi") {
            midiPlaybackStatus.textContent = t("midi.playback_midi");
        } else if (status.playing === "hourly") {
            midiPlaybackStatus.textContent = t("midi.playback_hourly");
        } else {
            midiPlaybackStatus.textContent = t("midi.playback_idle");
        }

        midiStop.disabled = !["midi", "hourly"].includes(status.playing);
    } catch (error) {
        midiPlaybackStatus.textContent = t("midi.playback_unreachable");
        midiStop.disabled = true;
    }
}

async function stopPlayback() {
    try {
        const result = await postJson("/api/midi/stop");
        showMessage(result.message || t("midi.stop_sent"));
        await refreshPlaybackStatus();
    } catch (error) {
        showMessage(error.message, true);
    }
}

midiNewFolder.addEventListener("click", createFolder);

midiUpload.addEventListener("click", () => {
    midiFileInput.click();
});

midiFileInput.addEventListener("change", () => {
    uploadFiles(Array.from(midiFileInput.files));
});

midiStop.addEventListener("click", stopPlayback);

async function initializeMidiPage() {
   await loadFolder("");
   await refreshPlaybackStatus();
   await refreshSpeakerAvailability();
   await updateTimestamp();

   window.setInterval(updateTimestamp, 5000);

   statusTimer = window.setInterval(() => {
      refreshPlaybackStatus();
      refreshSpeakerAvailability();
   }, 3000);
}

window.addEventListener("wallclock-language-changed", () => {
   loadFolder(currentFolder);
   refreshPlaybackStatus();
   updateTimestamp();
});

initializeMidiPage();
