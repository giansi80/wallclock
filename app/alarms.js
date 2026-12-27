"use strict";

document.documentElement.dataset.theme =
  localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const $ = id => document.getElementById(id);

const DAY_NAMES = ["Lun", "Mar", "Mer", "Gio", "Ven", "Sab", "Dom"];

let availablePatterns = [];
let availableMidis = [];
let currentState = null;
let editingAlarmId = null;

function setStatus(message, kind = "") {
  const el = $("alarms-status");
  el.textContent = message;
  el.className = "alarms-status";
  if (kind === "ok") el.classList.add("is-ok");
  else if (kind === "error") el.classList.add("is-error");
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, { cache: "no-store", ...options });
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

function formatDuration(totalSeconds) {
  const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) {
    return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function specToValue(spec) {
  if (!spec || !spec.type || spec.type === "default") return "default:";
  return `${spec.type}:${spec.path || ""}`;
}

function valueToSpec(value) {
  const idx = String(value || "").indexOf(":");
  const type = idx >= 0 ? value.slice(0, idx) : "default";
  const path = idx >= 0 ? value.slice(idx + 1) : "";
  if (type === "pattern" || type === "midi") {
    return { type, path };
  }
  return { type: "default" };
}

function describeSound(spec, kind) {
  if (!spec || !spec.type || spec.type === "default") {
    return kind === "timer" ? "Suono base timer" : "Suono base sveglia";
  }
  if (spec.type === "pattern") {
    const found = availablePatterns.find(p => p.path === spec.path);
    return found ? `Pattern: ${found.name}` : `Pattern: ${spec.path}`;
  }
  if (spec.type === "midi") {
    return `MIDI: ${spec.path}`;
  }
  return "Suono base";
}

function describeDays(days) {
  if (!Array.isArray(days) || days.length === 0) return "Una volta";
  const sorted = [...days].sort((a, b) => a - b);
  if (sorted.length === 7) return "Tutti i giorni";
  if (sorted.join(",") === "0,1,2,3,4") return "Lun–Ven";
  if (sorted.join(",") === "5,6") return "Weekend";
  return sorted.map(d => DAY_NAMES[d] || "").filter(Boolean).join(", ");
}

function populateSoundSelect(selectEl, kind, currentSpec) {
  const previous = currentSpec ? specToValue(currentSpec) : (selectEl.value || "default:");
  selectEl.replaceChildren();

  const baseGroup = document.createElement("optgroup");
  baseGroup.label = "Base";
  const optBase = document.createElement("option");
  optBase.value = "default:";
  optBase.textContent = kind === "timer"
    ? "Standard Timer (BT + buzzer)"
    : "Standard Sveglia (BT + buzzer)";
  baseGroup.append(optBase);
  selectEl.append(baseGroup);

  const patGroup = document.createElement("optgroup");
  patGroup.label = "Patterns (.txt)";
  if (availablePatterns.length === 0) {
    const empty = document.createElement("option");
    empty.disabled = true;
    empty.textContent = "Nessun pattern valido";
    patGroup.append(empty);
  } else {
    availablePatterns.forEach(pat => {
      const opt = document.createElement("option");
      opt.value = `pattern:${pat.path}`;
      opt.textContent = `${pat.name} (${pat.path})`;
      patGroup.append(opt);
    });
  }
  selectEl.append(patGroup);

  const midiGroup = document.createElement("optgroup");
  midiGroup.label = "MIDI (BT con fallback base buzzer)";
  if (availableMidis.length === 0) {
    const empty = document.createElement("option");
    empty.disabled = true;
    empty.textContent = "Nessun file MIDI";
    midiGroup.append(empty);
  } else {
    availableMidis.forEach(midi => {
      const opt = document.createElement("option");
      opt.value = `midi:${midi.path}`;
      opt.textContent = midi.path;
      midiGroup.append(opt);
    });
  }
  selectEl.append(midiGroup);

  const hasOpt = Array.from(selectEl.options).some(opt => opt.value === previous);
  selectEl.value = hasOpt ? previous : "default:";
}

function switchTab(name) {
  const isTimer = name === "timer";
  $("tab-timer").classList.toggle("is-active", isTimer);
  $("tab-timer").setAttribute("aria-selected", String(isTimer));
  $("tab-alarms").classList.toggle("is-active", !isTimer);
  $("tab-alarms").setAttribute("aria-selected", String(!isTimer));
  $("panel-timer").hidden = !isTimer;
  $("panel-alarms").hidden = isTimer;
}

function renderState(data) {
  currentState = data;
  const timer = data.timer || { status: "idle", remaining_seconds: 0 };
  const alarms = Array.isArray(data.alarms) ? data.alarms : [];
  const next = data.next_alarm;
  const snooze = data.snooze;

  // Badge sui tab
  const timerBadge = $("tab-timer-badge");
  if (timer.status === "running" || timer.status === "paused") {
    timerBadge.textContent = formatDuration(timer.remaining_seconds);
    timerBadge.hidden = false;
  } else {
    timerBadge.hidden = true;
  }

  const enabledCount = alarms.filter(a => a.enabled).length;
  const alarmsBadge = $("tab-alarms-badge");
  if (enabledCount > 0) {
    alarmsBadge.textContent = String(enabledCount);
    alarmsBadge.hidden = false;
  } else {
    alarmsBadge.hidden = true;
  }

  // Sezione Timer
  const clockEl = $("timer-display-clock");
  const labelEl = $("timer-display-label");
  const activeCtrl = $("timer-active-controls");
  const pauseBtn = $("timer-pause-btn");

  if (timer.status === "running") {
    clockEl.textContent = formatDuration(timer.remaining_seconds);
    labelEl.textContent = `${timer.label || "Timer"} · In esecuzione`;
    pauseBtn.textContent = "Pausa";
    activeCtrl.hidden = false;
  } else if (timer.status === "paused") {
    clockEl.textContent = formatDuration(timer.remaining_seconds);
    labelEl.textContent = `${timer.label || "Timer"} · In pausa`;
    pauseBtn.textContent = "Riprendi";
    activeCtrl.hidden = false;
  } else {
    const customSec = getCustomTimerSeconds();
    clockEl.textContent = formatDuration(customSec);
    labelEl.textContent = "Timer pronto";
    activeCtrl.hidden = true;
  }

  // Riepilogo prossima sveglia e Snooze
  $("next-alarm-summary").textContent = next
    ? `Prossima sveglia: ${next.day_label} alle ${next.time} (${next.label})`
    : "Nessuna sveglia attiva.";

  const snoozeBanner = $("snooze-banner");
  if (snooze && snooze.remaining_seconds > 0) {
    $("snooze-banner-text").textContent =
      `Snooze attivo (${snooze.label || "Sveglia"}): risuonerà tra ${formatDuration(snooze.remaining_seconds)}`;
    snoozeBanner.hidden = false;
  } else {
    snoozeBanner.hidden = true;
  }

  // Elenco sveglie
  const listEl = $("alarms-list");
  listEl.replaceChildren();
  if (alarms.length === 0) {
    const empty = document.createElement("p");
    empty.className = "alm-empty";
    empty.textContent = "Nessuna sveglia configurata. Premi \"+ Nuova sveglia\" per aggiungerne una.";
    listEl.append(empty);
    return;
  }

  alarms.forEach(alarm => {
    const row = document.createElement("div");
    row.className = "alarm-item";
    if (!alarm.enabled) row.classList.add("is-disabled");

    const main = document.createElement("div");
    main.className = "alarm-main";

    const timeEl = document.createElement("div");
    timeEl.className = "alarm-time";
    timeEl.textContent = alarm.time;

    const info = document.createElement("div");
    info.className = "alarm-info";

    const lbl = document.createElement("div");
    lbl.className = "alarm-label";
    lbl.textContent = alarm.label || "Sveglia";

    const meta = document.createElement("div");
    meta.className = "alarm-meta";
    meta.textContent = `${describeDays(alarm.days)} · ${describeSound(alarm.sound, "alarm")} · Snooze ${alarm.snooze_minutes} min`;

    info.append(lbl, meta);
    main.append(timeEl, info);

    const actions = document.createElement("div");
    actions.className = "alarm-actions";

    const toggleLbl = document.createElement("label");
    toggleLbl.className = "alarm-toggle";
    const toggleCb = document.createElement("input");
    toggleCb.type = "checkbox";
    toggleCb.checked = Boolean(alarm.enabled);
    toggleCb.addEventListener("change", async () => {
      try {
        const res = await postJson("/api/alarms/toggle", { id: alarm.id, enabled: toggleCb.checked });
        renderState(res);
        setStatus(toggleCb.checked ? `Sveglia ${alarm.time} attivata.` : `Sveglia ${alarm.time} disattivata.`, "ok");
      } catch (error) {
        toggleCb.checked = !toggleCb.checked;
        setStatus(error.message, "error");
      }
    });
    toggleLbl.append(toggleCb, document.createTextNode(alarm.enabled ? "Attiva" : "Spenta"));

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "alm-btn";
    editBtn.textContent = "Modifica";
    editBtn.addEventListener("click", () => openAlarmModal(alarm));

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "alm-btn danger";
    delBtn.textContent = "Elimina";
    delBtn.addEventListener("click", async () => {
      if (!window.confirm(`Eliminare la sveglia "${alarm.label}" (${alarm.time})?`)) return;
      try {
        const res = await postJson("/api/alarms/delete", { id: alarm.id });
        renderState(res);
        setStatus("Sveglia eliminata.", "ok");
      } catch (error) {
        setStatus(error.message, "error");
      }
    });

    actions.append(toggleLbl, editBtn, delBtn);
    row.append(main, actions);
    listEl.append(row);
  });
}

function getCustomTimerSeconds() {
  const h = Math.max(0, Math.min(23, parseInt($("timer-hours").value, 10) || 0));
  const m = Math.max(0, Math.min(59, parseInt($("timer-minutes").value, 10) || 0));
  const s = Math.max(0, Math.min(59, parseInt($("timer-seconds").value, 10) || 0));
  return h * 3600 + m * 60 + s;
}

async function startTimerWithDuration(seconds, customLabel = "") {
  if (seconds < 1) {
    setStatus("Imposta una durata di almeno 1 secondo.", "error");
    return;
  }
  const label = customLabel || $("timer-label").value.trim() || `Timer ${formatDuration(seconds)}`;
  const sound = valueToSpec($("timer-sound").value);
  try {
    const res = await postJson("/api/timers/start", { duration_seconds: seconds, label, sound });
    renderState(res);
    setStatus(`Timer avviato (${formatDuration(seconds)}).`, "ok");
  } catch (error) {
    setStatus(error.message, "error");
  }
}

function setModalDays(days) {
  const set = new Set(days || []);
  document.querySelectorAll("#alarm-days .alm-day-chip").forEach(btn => {
    btn.classList.toggle("is-selected", set.has(Number(btn.dataset.day)));
  });
}

function getModalDays() {
  const days = [];
  document.querySelectorAll("#alarm-days .alm-day-chip.is-selected").forEach(btn => {
    days.push(Number(btn.dataset.day));
  });
  return days.sort((a, b) => a - b);
}

function openAlarmModal(alarm = null) {
  editingAlarmId = alarm ? alarm.id : null;
  $("alarm-modal-title").textContent = alarm ? `Modifica sveglia (${alarm.time})` : "Nuova sveglia";
  $("alarm-time").value = alarm ? alarm.time : "07:00";
  $("alarm-snooze").value = String(alarm ? alarm.snooze_minutes : 5);
  $("alarm-label").value = alarm ? alarm.label : "";
  setModalDays(alarm ? alarm.days : []);
  populateSoundSelect($("alarm-sound"), "alarm", alarm ? alarm.sound : { type: "default" });
  $("alarm-modal").hidden = false;
}

function closeAlarmModal() {
  $("alarm-modal").hidden = true;
}

async function saveAlarmFromModal() {
  const payload = {
    id: editingAlarmId || "",
    time: $("alarm-time").value,
    label: $("alarm-label").value.trim() || "Sveglia",
    days: getModalDays(),
    snooze_minutes: Number($("alarm-snooze").value) || 5,
    sound: valueToSpec($("alarm-sound").value),
    enabled: true,
  };
  try {
    const res = await postJson("/api/alarms/save", payload);
    closeAlarmModal();
    renderState(res);
    setStatus(`Sveglia ${payload.time} salvata.`, "ok");
  } catch (error) {
    setStatus(error.message, "error");
  }
}

async function loadAll(full = false) {
  try {
    const data = await apiRequest(`/api/alarms/status${full ? "?full=1" : ""}`);
    if (full) {
      availablePatterns = data.patterns || [];
      availableMidis = data.midis || [];
      populateSoundSelect($("timer-sound"), "timer", data.timer?.sound || { type: "default" });
      populateSoundSelect($("alarm-sound"), "alarm", { type: "default" });
    }
    renderState(data);
  } catch (error) {
    setStatus(error.message, "error");
  }
}

async function updateHeaderNetwork() {
  try {
    const response = await fetch("/data.json?t=" + Date.now(), { cache: "no-store" });
    if (!response.ok) return;
    const data = await response.json();
    const network = data.network || {};
    $("network-dot").classList.toggle("offline", !network.online);
    const netLabel = network.type === "wifi"
      ? "WI-FI ONLINE"
      : (network.type === "network" ? "RETE ONLINE" : "ETHERNET ONLINE");
    $("network-label").textContent = network.online ? netLabel : "RETE ASSENTE";
    $("updated-at").textContent = data.updated_at
      ? `Aggiornato alle ${new Date(data.updated_at).toLocaleTimeString("it-IT")}`
      : "Dati aggiornati";
  } catch {
    // Mantiene ultimo stato header
  }
}

// Event listeners
$("tab-timer").addEventListener("click", () => switchTab("timer"));
$("tab-alarms").addEventListener("click", () => switchTab("alarms"));

document.querySelectorAll("[data-preset]").forEach(btn => {
  btn.addEventListener("click", () => {
    const sec = Number(btn.dataset.preset);
    startTimerWithDuration(sec, `Timer ${btn.textContent}`);
  });
});

["timer-hours", "timer-minutes", "timer-seconds"].forEach(id => {
  $(id).addEventListener("input", () => {
    if (currentState?.timer?.status === "idle") {
      $("timer-display-clock").textContent = formatDuration(getCustomTimerSeconds());
    }
  });
});

$("timer-start-btn").addEventListener("click", () => {
  startTimerWithDuration(getCustomTimerSeconds());
});

$("timer-pause-btn").addEventListener("click", async () => {
  if (!currentState?.timer) return;
  const endpoint = currentState.timer.status === "running" ? "/api/timers/pause" : "/api/timers/resume";
  try {
    const res = await postJson(endpoint);
    renderState(res);
  } catch (error) {
    setStatus(error.message, "error");
  }
});

$("timer-cancel-btn").addEventListener("click", async () => {
  try {
    const res = await postJson("/api/timers/cancel");
    renderState(res);
    setStatus("Timer annullato.");
  } catch (error) {
    setStatus(error.message, "error");
  }
});

$("timer-test-sound").addEventListener("click", async () => {
  try {
    await postJson("/api/alarms/test", { kind: "timer", sound: valueToSpec($("timer-sound").value) });
    setStatus("Prova suono timer avviata.", "ok");
  } catch (error) {
    setStatus(error.message, "error");
  }
});

$("alarm-add-btn").addEventListener("click", () => openAlarmModal(null));
$("alarm-modal-close").addEventListener("click", closeAlarmModal);
$("alarm-modal-cancel").addEventListener("click", closeAlarmModal);
$("alarm-modal-save").addEventListener("click", saveAlarmFromModal);
$("alarm-modal").addEventListener("click", event => {
  if (event.target === $("alarm-modal")) closeAlarmModal();
});

document.querySelectorAll("#alarm-days .alm-day-chip").forEach(btn => {
  btn.addEventListener("click", () => btn.classList.toggle("is-selected"));
});

document.querySelectorAll("[data-days-preset]").forEach(btn => {
  btn.addEventListener("click", () => {
    const preset = btn.dataset.daysPreset;
    if (preset === "once") setModalDays([]);
    else if (preset === "weekdays") setModalDays([0, 1, 2, 3, 4]);
    else if (preset === "weekend") setModalDays([5, 6]);
    else if (preset === "daily") setModalDays([0, 1, 2, 3, 4, 5, 6]);
  });
});

$("alarm-test-sound").addEventListener("click", async () => {
  try {
    await postJson("/api/alarms/test", { kind: "alarm", sound: valueToSpec($("alarm-sound").value) });
    setStatus("Prova suono sveglia avviata.", "ok");
  } catch (error) {
    setStatus(error.message, "error");
  }
});

$("snooze-cancel-btn").addEventListener("click", async () => {
  try {
    const res = await postJson("/api/alarms/cancel-snooze");
    renderState(res);
    setStatus("Snooze annullato.");
  } catch (error) {
    setStatus(error.message, "error");
  }
});

// Apri tab sveglie se richiesto da hash #alarms
if (window.location.hash === "#alarms") {
  switchTab("alarms");
}

loadAll(true);
updateHeaderNetwork();
window.setInterval(() => loadAll(false), 1000);
window.setInterval(updateHeaderNetwork, 5000);
