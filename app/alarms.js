"use strict";

document.documentElement.dataset.theme =
  localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const $ = id => document.getElementById(id);
const i18n = window.WallClockI18n;
const t = (key, vars) => (i18n ? i18n.t(key, vars) : key);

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
    return kind === "timer" ? t("alarms.sound_default_timer") : t("alarms.sound_default_alarm");
  }
  if (spec.type === "pattern") {
    const found = availablePatterns.find(p => p.path === spec.path);
    return found ? `Pattern: ${found.name}` : `Pattern: ${spec.path}`;
  }
  if (spec.type === "midi") {
    return `MIDI: ${spec.path}`;
  }
  return t("alarms.sound_default_generic");
}

function describeDays(days) {
  if (!Array.isArray(days) || days.length === 0) return t("days.once");
  const sorted = [...days].sort((a, b) => a - b);
  if (sorted.length === 7) return t("days.daily");
  if (sorted.join(",") === "0,1,2,3,4") return t("days.weekdays");
  if (sorted.join(",") === "5,6") return t("days.weekend");
  return sorted.map(d => (i18n ? i18n.dayShort(d) : "")).filter(Boolean).join(", ");
}

function populateSoundSelect(selectEl, kind, currentSpec) {
  const previous = currentSpec ? specToValue(currentSpec) : (selectEl.value || "default:");
  selectEl.replaceChildren();

  const baseGroup = document.createElement("optgroup");
  baseGroup.label = t("alarms.sound_group_base");
  const optBase = document.createElement("option");
  optBase.value = "default:";
  optBase.textContent = kind === "timer"
    ? t("alarms.sound_opt_timer_std")
    : t("alarms.sound_opt_alarm_std");
  baseGroup.append(optBase);
  selectEl.append(baseGroup);

  const patGroup = document.createElement("optgroup");
  patGroup.label = t("alarms.sound_group_patterns");
  if (availablePatterns.length === 0) {
    const empty = document.createElement("option");
    empty.disabled = true;
    empty.textContent = t("alarms.sound_no_patterns");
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
  midiGroup.label = t("alarms.sound_group_midi");
  if (availableMidis.length === 0) {
    const empty = document.createElement("option");
    empty.disabled = true;
    empty.textContent = t("alarms.sound_no_midis");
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
    labelEl.textContent = t("alarms.timer_running", { label: timer.label || t("ring_overlay.default_timer") });
    pauseBtn.textContent = t("alarms.timer_pause");
    activeCtrl.hidden = false;
  } else if (timer.status === "paused") {
    clockEl.textContent = formatDuration(timer.remaining_seconds);
    labelEl.textContent = t("alarms.timer_paused", { label: timer.label || t("ring_overlay.default_timer") });
    pauseBtn.textContent = t("alarms.timer_resume");
    activeCtrl.hidden = false;
  } else {
    const customSec = getCustomTimerSeconds();
    clockEl.textContent = formatDuration(customSec);
    labelEl.textContent = t("alarms.timer_ready");
    activeCtrl.hidden = true;
  }

  // Riepilogo prossima sveglia e Snooze
  if (next) {
    let dayLabel = next.day_label || "";
    if (typeof next.day_offset === "number") {
      if (next.day_offset === 0) dayLabel = t("days.today");
      else if (next.day_offset === 1) dayLabel = t("days.tomorrow");
      else if (typeof next.weekday === "number" && i18n) dayLabel = i18n.dayShort(next.weekday);
    }
    $("next-alarm-summary").textContent = t("alarms.next_alarm_summary", {
      day: dayLabel,
      time: next.time,
      label: next.label,
    });
  } else {
    $("next-alarm-summary").textContent = t("alarms.no_active_alarm");
  }

  const snoozeBanner = $("snooze-banner");
  if (snooze && snooze.remaining_seconds > 0) {
    $("snooze-banner-text").textContent = t("alarms.snooze_banner", {
      label: snooze.label || t("ring_overlay.default_alarm"),
      remaining: formatDuration(snooze.remaining_seconds),
    });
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
    empty.textContent = t("alarms.empty");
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
    lbl.textContent = alarm.label || t("ring_overlay.default_alarm");

    const meta = document.createElement("div");
    meta.className = "alarm-meta";
    meta.textContent = `${describeDays(alarm.days)} · ${describeSound(alarm.sound, "alarm")} · ${t("alarms.meta_snooze", { minutes: alarm.snooze_minutes })}`;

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
        setStatus(
          t(toggleCb.checked ? "alarms.alarm_enabled_msg" : "alarms.alarm_disabled_msg", { time: alarm.time }),
          "ok"
        );
      } catch (error) {
        toggleCb.checked = !toggleCb.checked;
        setStatus(error.message, "error");
      }
    });
    toggleLbl.append(
      toggleCb,
      document.createTextNode(t(alarm.enabled ? "alarms.status_enabled" : "alarms.status_disabled"))
    );

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "alm-btn";
    editBtn.textContent = t("common.edit");
    editBtn.addEventListener("click", () => openAlarmModal(alarm));

    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "alm-btn danger";
    delBtn.textContent = t("common.delete");
    delBtn.addEventListener("click", async () => {
      if (!window.confirm(t("alarms.alarm_delete_confirm", { label: alarm.label, time: alarm.time }))) return;
      try {
        const res = await postJson("/api/alarms/delete", { id: alarm.id });
        renderState(res);
        setStatus(t("alarms.alarm_deleted_msg"), "ok");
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
    setStatus(t("alarms.timer_min_duration"), "error");
    return;
  }
  const label = customLabel || $("timer-label").value.trim() || `Timer ${formatDuration(seconds)}`;
  const sound = valueToSpec($("timer-sound").value);
  try {
    const res = await postJson("/api/timers/start", { duration_seconds: seconds, label, sound });
    renderState(res);
    setStatus(t("alarms.timer_started", { duration: formatDuration(seconds) }), "ok");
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
  $("alarm-modal-title").textContent = alarm
    ? t("alarms.modal_edit_title", { time: alarm.time })
    : t("alarms.modal_new_title");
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
    label: $("alarm-label").value.trim() || t("ring_overlay.default_alarm"),
    days: getModalDays(),
    snooze_minutes: Number($("alarm-snooze").value) || 5,
    sound: valueToSpec($("alarm-sound").value),
    enabled: true,
  };
  try {
    const res = await postJson("/api/alarms/save", payload);
    closeAlarmModal();
    renderState(res);
    setStatus(t("alarms.alarm_saved_msg", { time: payload.time }), "ok");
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
    $("network-label").textContent = t("header.network");
    $("network-label").title = i18n
      ? i18n.networkLabel(network)
      : (network.online ? "ONLINE" : "OFFLINE");
    $("updated-at").textContent = data.updated_at
      ? t("common.updated_at", { time: i18n ? i18n.formatTime(data.updated_at) : new Date(data.updated_at).toLocaleTimeString() })
      : t("common.data_updated");
  } catch {
    $("network-dot").classList.add("offline");
    $("network-label").textContent = t("header.network");
    $("network-label").title = t("common.data_unavailable");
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
    setStatus(t("alarms.timer_cancelled"));
  } catch (error) {
    setStatus(error.message, "error");
  }
});

$("timer-test-sound").addEventListener("click", async () => {
  try {
    await postJson("/api/alarms/test", { kind: "timer", sound: valueToSpec($("timer-sound").value) });
    setStatus(t("alarms.timer_test_started"), "ok");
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
    setStatus(t("alarms.alarm_test_started"), "ok");
  } catch (error) {
    setStatus(error.message, "error");
  }
});

$("snooze-cancel-btn").addEventListener("click", async () => {
  try {
    const res = await postJson("/api/alarms/cancel-snooze");
    renderState(res);
    setStatus(t("alarms.snooze_cancelled"));
  } catch (error) {
    setStatus(error.message, "error");
  }
});

// Apri tab sveglie se richiesto da hash #alarms
if (window.location.hash === "#alarms") {
  switchTab("alarms");
}

window.addEventListener("wallclock-language-changed", () => {
  loadAll(true);
  updateHeaderNetwork();
});
loadAll(true);
updateHeaderNetwork();
window.setInterval(() => loadAll(false), 1000);
window.setInterval(updateHeaderNetwork, 5000);
