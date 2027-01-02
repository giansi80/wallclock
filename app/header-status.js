"use strict";

// Gestione centralizzata dell'inattività (30s): nasconde cursore e scrollbar su tutte le pagine
if (!window.__wallclockIdleInit) {
    window.__wallclockIdleInit = true;

    const CURSOR_IDLE_MS = 30000;
    const ACTIVITY_POST_THROTTLE_MS = 1000;
    let cursorIdleTimer = null;
    let lastPointerX = null;
    let lastPointerY = null;
    let lastParentNotifyMs = 0;

    function resetCursorIdleTimer() {
        document.documentElement.classList.remove("cursor-hidden");
        clearTimeout(cursorIdleTimer);
        cursorIdleTimer = setTimeout(() => {
            document.documentElement.classList.add("cursor-hidden");
        }, CURSOR_IDLE_MS);
    }

    function notifyParentActivity() {
        if (window.parent === window) return;
        const now = Date.now();
        if (now - lastParentNotifyMs < ACTIVITY_POST_THROTTLE_MS) return;
        lastParentNotifyMs = now;
        try {
            window.parent.postMessage(
                { type: "wallclock-activity" },
                window.location.origin
            );
        } catch (error) {
            // Ignora errori se il frame parent non è accessibile
        }
    }

    function handleIdleActivity(event) {
        // Ignora eventi sintetici con coordinate identiche (es. reflow da sparizione scrollbar o aggiornamenti DOM)
        if (event && (event.type === "mousemove" || event.type === "pointermove")) {
            if (event.clientX === lastPointerX && event.clientY === lastPointerY) {
                return;
            }
            lastPointerX = event.clientX;
            lastPointerY = event.clientY;
        }
        resetCursorIdleTimer();
        notifyParentActivity();
    }

    [
        "mousemove",
        "pointermove",
        "pointerdown",
        "touchstart",
        "keydown",
        "wheel",
        "scroll"
    ].forEach(eventName => {
        window.addEventListener(eventName, handleIdleActivity, {
            passive: true,
            capture: true
        });
    });

    window.addEventListener("message", event => {
        if (event.origin !== window.location.origin || !event.data) return;
        if (event.data.type === "wallclock-activity") {
            resetCursorIdleTimer();
        }
    });

    document.addEventListener("visibilitychange", () => {
        if (!document.hidden) {
            resetCursorIdleTimer();
        }
    });

    resetCursorIdleTimer();
}

const midiIndicator = document.getElementById("midi-playing-indicator");

async function updateMidiIndicator() {
    if (!midiIndicator) return;

    try {
        const response = await fetch("/api/midi/status", {
            cache: "no-store"
        });

        if (!response.ok) {
            throw new Error("Stato audio non disponibile");
        }

        const status = await response.json();
        midiIndicator.hidden = status.playing !== "midi";

    } catch (error) {
        midiIndicator.hidden = true;
    }
}

updateMidiIndicator();
window.setInterval(updateMidiIndicator, 3000);

// Sincronizzazione centralizzata del tema (dark / light / auto Alba-Tramonto) su tutte le pagine
async function syncWallclockTheme() {
    try {
        const response = await fetch("/api/theme-settings", { cache: "no-store" });
        if (!response.ok) return;
        const info = await response.json();
        const effective = info.effective === "light" ? "light" : "dark";
        const mode = ["dark", "light", "auto"].includes(info.mode) ? info.mode : effective;
        document.documentElement.dataset.theme = effective;
        localStorage.setItem("wallclock-theme", effective);
        localStorage.setItem("wallclock-theme-mode", mode);
        window.dispatchEvent(new CustomEvent("wallclock-theme-synced", { detail: info }));
    } catch {
        // Mantiene il tema attuale in localStorage
    }
}

syncWallclockTheme();
window.setInterval(syncWallclockTheme, 30000);

// --- Salvaschermo HTML5 con orario fluttuante a bassissima CPU ---
if (!window.__wallclockScreensaverInit) {
    window.__wallclockScreensaverInit = true;

    const isTopWindow = window.parent === window;
    let ssConfig = {
        enabled: false,
        timeout_minutes: 5,
        show_seconds: false,
        show_date: true,
        show_weather: true,
    };

    let ssOverlay = null;
    let ssBox = null;
    let ssTimeEl = null;
    let ssDateEl = null;
    let ssWeatherEl = null;

    let ssActive = false;
    let ssPreviewMode = false;
    let ssIdleTimer = null;
    let ssClockTimer = null;
    let ssMoveTimer = null;
    let ssDataTimer = null;
    let ssSuppressClickUntil = 0;
    let ssLastPos = null;
    let ssWakePointerOrigin = null;

    function ensureScreensaverDom() {
        if (ssOverlay) return;
        ssOverlay = document.createElement("div");
        ssOverlay.id = "wallclock-screensaver";
        ssOverlay.className = "wallclock-screensaver";
        ssOverlay.setAttribute("role", "presentation");
        ssOverlay.hidden = true;

        ssBox = document.createElement("div");
        ssBox.className = "wallclock-ss-box";

        ssTimeEl = document.createElement("div");
        ssTimeEl.className = "wallclock-ss-time";
        ssTimeEl.textContent = "--:--";

        ssDateEl = document.createElement("div");
        ssDateEl.className = "wallclock-ss-date";

        ssWeatherEl = document.createElement("div");
        ssWeatherEl.className = "wallclock-ss-weather";
        ssWeatherEl.hidden = true;

        ssBox.append(ssTimeEl, ssDateEl, ssWeatherEl);
        ssOverlay.append(ssBox);
        document.body.append(ssOverlay);
    }

    function hasBlockingOverlayOpen() {
        const selectors = [
            "#advanced-settings-modal:not([hidden])",
            ".adv-modal:not([hidden])",
            ".alm-modal:not([hidden])",
            ".settings-panel.open",
            "#pattern-modal:not([hidden])",
            "#editor-modal:not([hidden])",
            "#wallclock-ring-overlay:not([hidden])",
            "#wallclock-kuma-overlay:not([hidden])",
        ];
        return selectors.some(sel => Boolean(document.querySelector(sel)));
    }

    function updateScreensaverClock(cfg) {
        if (!ssTimeEl) return;
        const now = new Date();
        const i18n = window.WallClockI18n;
        ssTimeEl.textContent = i18n
            ? i18n.formatTime(now, {
                hour: "2-digit",
                minute: "2-digit",
                ...(cfg.show_seconds ? { second: "2-digit" } : {}),
            })
            : now.toLocaleTimeString("en-GB", {
                hour: "2-digit",
                minute: "2-digit",
                ...(cfg.show_seconds ? { second: "2-digit" } : {}),
                hour12: false,
            });
        if (cfg.show_date) {
            ssDateEl.textContent = i18n
                ? i18n.formatDate(now, { weekday: "long", day: "numeric", month: "long" })
                : now.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
            ssDateEl.hidden = false;
        } else {
            ssDateEl.hidden = true;
        }
    }

    function moveScreensaverBox(immediate = false) {
        if (!ssBox || !ssActive) return;
        const margin = 24;
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        const rect = ssBox.getBoundingClientRect();
        const maxX = Math.max(margin, vw - rect.width - margin);
        const maxY = Math.max(margin, vh - rect.height - margin);
        const spanX = Math.max(0, maxX - margin);
        const spanY = Math.max(0, maxY - margin);

        let nx;
        let ny;

        if (immediate || !ssLastPos) {
            nx = Math.round(margin + spanX / 2);
            ny = Math.round(margin + spanY / 2);
        } else {
            // Sceglie una nuova posizione sufficientemente distante dalla precedente
            let bestDist = -1;
            nx = margin;
            ny = margin;
            for (let attempt = 0; attempt < 8; attempt++) {
                const cx = Math.round(margin + Math.random() * spanX);
                const cy = Math.round(margin + Math.random() * spanY);
                const dist = Math.hypot(cx - ssLastPos.x, cy - ssLastPos.y);
                if (dist > bestDist) {
                    bestDist = dist;
                    nx = cx;
                    ny = cy;
                }
                if (dist >= Math.max(80, Math.min(spanX, spanY) * 0.45)) {
                    break;
                }
            }
        }

        ssLastPos = { x: nx, y: ny };
        if (immediate) {
            ssBox.classList.remove("is-gliding");
            ssBox.style.transform = `translate3d(${nx}px, ${ny}px, 0)`;
            // Forza reflow prima di riabilitare la transizione fluida
            void ssBox.offsetWidth;
            ssBox.classList.add("is-gliding");
        } else {
            ssBox.classList.add("is-gliding");
            ssBox.style.transform = `translate3d(${nx}px, ${ny}px, 0)`;
        }
    }

    async function checkScreensaverData(cfg, allowAutoWake = true) {
        try {
            // Risveglio automatico solo se esiste almeno un monitor DOWN non ancora riconosciuto
            let hasDown = Boolean(window.__wallclockHasUnackedKumaDown);
            try {
                const alertResp = await fetch("/api/uptime-kuma/alerts", { cache: "no-store" });
                if (alertResp.ok) {
                    const alertData = await alertResp.json();
                    hasDown = Boolean(
                        Array.isArray(alertData.unacknowledged_down)
                        && alertData.unacknowledged_down.length > 0
                    );
                    window.__wallclockHasUnackedKumaDown = hasDown;
                }
            } catch {
                // Mantiene l'ultimo stato noto
            }

            if (hasDown && allowAutoWake && !ssPreviewMode) {
                if (ssActive) hideScreensaver();
                return true;
            }

            const response = await fetch("/data.json?t=" + Date.now(), { cache: "no-store" });
            if (!response.ok) return hasDown;
            const data = await response.json();

            if (ssWeatherEl) {
                const weather = data.weather;
                if (cfg.show_weather && weather && weather.enabled && weather.available && weather.current) {
                    const cur = weather.current;
                    const temp = cur.temperature_c != null ? `${cur.temperature_c.toFixed(1)} °C` : "";
                    const desc = window.WallClockI18n
                        ? window.WallClockI18n.describeWmo(cur.weather_code, cur.description || "")
                        : (cur.description || "");
                    const label = [temp, desc].filter(Boolean).join(" · ");
                    ssWeatherEl.textContent = label;
                    ssWeatherEl.hidden = !label;
                } else {
                    ssWeatherEl.hidden = true;
                }
            }
            return hasDown;
        } catch {
            return false;
        }
    }

    async function showScreensaver(overrideConfig = null, preview = false) {
        if (!isTopWindow) return;
        const cfg = overrideConfig ? { ...ssConfig, ...overrideConfig } : ssConfig;

        if (!preview) {
            if (!cfg.enabled || hasBlockingOverlayOpen()) {
                scheduleScreensaverIdle();
                return;
            }
            const hasDown = await checkScreensaverData(cfg, false);
            if (hasDown) {
                scheduleScreensaverIdle();
                return;
            }
        }

        ensureScreensaverDom();
        ssPreviewMode = Boolean(preview);
        ssActive = true;
        ssWakePointerOrigin = null;
        clearTimeout(ssIdleTimer);
        clearInterval(ssClockTimer);
        clearInterval(ssMoveTimer);
        clearInterval(ssDataTimer);

        updateScreensaverClock(cfg);
        ssOverlay.hidden = false;
        ssOverlay.classList.remove("is-visible");
        moveScreensaverBox(true);
        requestAnimationFrame(() => {
            if (ssActive && ssOverlay) ssOverlay.classList.add("is-visible");
        });

        await checkScreensaverData(cfg, !preview);
        // Ricalcola posizione nel caso la riga meteo abbia cambiato altezza
        if (ssActive) moveScreensaverBox(true);

        ssClockTimer = window.setInterval(() => updateScreensaverClock(cfg), 1000);
        // Primo spostamento morbido dopo 2s, poi ogni 12s (CPU quasi a 0%)
        ssMoveTimer = window.setTimeout(() => {
            if (!ssActive) return;
            moveScreensaverBox(false);
            ssMoveTimer = window.setInterval(() => moveScreensaverBox(false), 12000);
        }, 2000);
        ssDataTimer = window.setInterval(() => checkScreensaverData(cfg, !preview), 5000);
    }

    function hideScreensaver() {
        if (!ssActive) return;
        ssActive = false;
        ssPreviewMode = false;
        ssWakePointerOrigin = null;
        ssSuppressClickUntil = Date.now() + 400;
        clearInterval(ssClockTimer);
        clearTimeout(ssMoveTimer);
        clearInterval(ssMoveTimer);
        clearInterval(ssDataTimer);
        if (ssOverlay) {
            ssOverlay.classList.remove("is-visible");
            ssOverlay.hidden = true;
        }
        scheduleScreensaverIdle();
    }

    function scheduleScreensaverIdle() {
        if (!isTopWindow) return;
        clearTimeout(ssIdleTimer);
        if (!ssConfig.enabled || ssActive) return;
        const delayMs = Math.max(1, Number(ssConfig.timeout_minutes) || 5) * 60 * 1000;
        ssIdleTimer = window.setTimeout(() => showScreensaver(null, false), delayMs);
    }

    async function syncScreensaverConfig() {
        if (!isTopWindow) return;
        try {
            const response = await fetch("/api/screensaver-settings", { cache: "no-store" });
            if (!response.ok) return;
            const data = await response.json();
            if (!data.screensaver) return;
            const changed = JSON.stringify(data.screensaver) !== JSON.stringify(ssConfig);
            ssConfig = data.screensaver;
            if (!ssConfig.enabled && ssActive && !ssPreviewMode) {
                hideScreensaver();
            } else if (changed && !ssActive) {
                scheduleScreensaverIdle();
            }
        } catch {
            // Mantiene configurazione corrente
        }
    }

    if (isTopWindow) {
        // Assorbe il primo tocco/tasto che risveglia il salvaschermo per non cliccare sotto
        ["pointerdown", "touchstart", "mousedown", "keydown"].forEach(eventName => {
            window.addEventListener(eventName, event => {
                if (ssActive) {
                    event.preventDefault();
                    event.stopPropagation();
                    hideScreensaver();
                    return;
                }
                scheduleScreensaverIdle();
            }, { capture: true, passive: false });
        });

        window.addEventListener("click", event => {
            if (ssActive || Date.now() < ssSuppressClickUntil) {
                event.preventDefault();
                event.stopPropagation();
                if (ssActive) hideScreensaver();
            }
        }, { capture: true });

        window.addEventListener("mousemove", event => {
            if (ssActive) {
                if (!ssWakePointerOrigin) {
                    ssWakePointerOrigin = { x: event.clientX, y: event.clientY };
                    return;
                }
                if (Math.hypot(event.clientX - ssWakePointerOrigin.x, event.clientY - ssWakePointerOrigin.y) > 18) {
                    hideScreensaver();
                }
                return;
            }
            scheduleScreensaverIdle();
        }, { passive: true, capture: true });

        window.addEventListener("wheel", () => {
            if (ssActive) hideScreensaver();
            else scheduleScreensaverIdle();
        }, { passive: true, capture: true });

        window.addEventListener("resize", () => {
            if (ssActive) moveScreensaverBox(true);
        });

        window.addEventListener("message", event => {
            if (event.origin !== window.location.origin || !event.data) return;
            if (event.data.type === "wallclock-activity") {
                if (!ssActive) scheduleScreensaverIdle();
            } else if (event.data.type === "wallclock-screensaver-updated" && event.data.config) {
                ssConfig = event.data.config;
                if (!ssConfig.enabled && ssActive && !ssPreviewMode) {
                    hideScreensaver();
                } else if (!ssActive) {
                    scheduleScreensaverIdle();
                }
            } else if (event.data.type === "wallclock-screensaver-preview") {
                showScreensaver(event.data.config || null, true);
            }
        });

        window.addEventListener("wallclock-screensaver-updated", event => {
            if (event.detail) {
                ssConfig = event.detail;
                if (!ssConfig.enabled && ssActive && !ssPreviewMode) {
                    hideScreensaver();
                } else if (!ssActive) {
                    scheduleScreensaverIdle();
                }
            }
        });

        // Espone l'anteprima anche quando settings.html è aperto come pagina autonoma
        window.__wallclockPreviewScreensaver = cfg => showScreensaver(cfg || null, true);
        window.__wallclockHideScreensaver = () => hideScreensaver();

        syncScreensaverConfig();
        window.setInterval(syncScreensaverConfig, 30000);
    }
}

// --- Overlay globale STOP / SNOOZE quando suona una Sveglia o un Timer ---
if (!window.__wallclockRingOverlayInit && window.parent === window) {
    window.__wallclockRingOverlayInit = true;

    let ringOverlay = null;
    let ringBadgeEl = null;
    let ringTimeEl = null;
    let ringLabelEl = null;
    let ringSnoozeBtn = null;
    let ringStopBtn = null;
    let ringBusy = false;

    function ensureRingOverlayDom() {
        if (ringOverlay) return;
        ringOverlay = document.createElement("div");
        ringOverlay.id = "wallclock-ring-overlay";
        ringOverlay.className = "wallclock-ring-overlay";
        ringOverlay.setAttribute("role", "alertdialog");
        ringOverlay.setAttribute("aria-modal", "true");
        ringOverlay.hidden = true;

        const card = document.createElement("div");
        card.className = "wallclock-ring-card";

        ringBadgeEl = document.createElement("div");
        ringBadgeEl.className = "wallclock-ring-badge";
        ringBadgeEl.textContent = "SVEGLIA";

        ringTimeEl = document.createElement("div");
        ringTimeEl.className = "wallclock-ring-time";
        ringTimeEl.textContent = "--:--";

        ringLabelEl = document.createElement("div");
        ringLabelEl.className = "wallclock-ring-label";

        const actions = document.createElement("div");
        actions.className = "wallclock-ring-actions";

        ringSnoozeBtn = document.createElement("button");
        ringSnoozeBtn.type = "button";
        ringSnoozeBtn.className = "wallclock-ring-btn is-snooze";
        ringSnoozeBtn.textContent = "SNOOZE";
        ringSnoozeBtn.addEventListener("click", async () => {
            if (ringBusy) return;
            ringBusy = true;
            try {
                await fetch("/api/alarms/snooze", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: "{}",
                });
                if (ringOverlay) ringOverlay.hidden = true;
            } finally {
                ringBusy = false;
            }
        });

        ringStopBtn = document.createElement("button");
        ringStopBtn.type = "button";
        ringStopBtn.className = "wallclock-ring-btn is-stop";
        ringStopBtn.textContent = "STOP";
        ringStopBtn.addEventListener("click", async () => {
            if (ringBusy) return;
            ringBusy = true;
            try {
                await fetch("/api/alarms/dismiss", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: "{}",
                });
                if (ringOverlay) ringOverlay.hidden = true;
            } finally {
                ringBusy = false;
            }
        });

        actions.append(ringSnoozeBtn, ringStopBtn);
        card.append(ringBadgeEl, ringTimeEl, ringLabelEl, actions);
        ringOverlay.append(card);
        document.body.append(ringOverlay);
    }

    async function pollRingingState() {
        try {
            const response = await fetch("/api/alarms/status", { cache: "no-store" });
            if (!response.ok) return;
            const data = await response.json();
            const ringing = data.ringing;
            if (ringing) {
                if (typeof window.__wallclockHideScreensaver === "function") {
                    window.__wallclockHideScreensaver();
                }
                ensureRingOverlayDom();
                const i18n = window.WallClockI18n;
                const isTimer = ringing.kind === "timer";
                ringBadgeEl.textContent = i18n
                    ? i18n.t(isTimer ? "ring_overlay.badge_timer" : "ring_overlay.badge_alarm")
                    : (isTimer ? "TIMER FINISHED" : "ALARM");
                ringTimeEl.textContent = ringing.time_label || (i18n
                    ? i18n.formatTime(new Date(), { hour: "2-digit", minute: "2-digit" })
                    : new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false }));
                ringLabelEl.textContent = ringing.label || (i18n
                    ? i18n.t(isTimer ? "ring_overlay.default_timer" : "ring_overlay.default_alarm")
                    : (isTimer ? "Timer" : "Alarm"));
                ringSnoozeBtn.textContent = isTimer
                    ? (i18n ? i18n.t("ring_overlay.snooze_timer") : "+1 MIN")
                    : (i18n ? i18n.t("ring_overlay.snooze_alarm", { minutes: ringing.snooze_minutes || 5 }) : `SNOOZE (+${ringing.snooze_minutes || 5} min)`);
                ringStopBtn.textContent = i18n ? i18n.t("ring_overlay.stop") : "STOP";
                ringOverlay.hidden = false;
            } else if (ringOverlay && !ringOverlay.hidden) {
                ringOverlay.hidden = true;
            }
        } catch {
            // Ignora errori temporanei di rete
        }
    }

    pollRingingState();
    window.setInterval(pollRingingState, 2000);
}

// --- Overlay globale ACKNOWLEDGE quando un monitor Uptime Kuma è DOWN ---
if (!window.__wallclockKumaOverlayInit && window.parent === window) {
    window.__wallclockKumaOverlayInit = true;
    window.__wallclockHasUnackedKumaDown = false;

    let kumaOverlay = null;
    let kumaBadgeEl = null;
    let kumaTitleEl = null;
    let kumaListEl = null;
    let kumaHintEl = null;
    let kumaAckBtn = null;
    let kumaAckBusy = false;

    function ensureKumaOverlayDom() {
        if (kumaOverlay) return;
        kumaOverlay = document.createElement("div");
        kumaOverlay.id = "wallclock-kuma-overlay";
        kumaOverlay.className = "wallclock-kuma-overlay";
        kumaOverlay.setAttribute("role", "alertdialog");
        kumaOverlay.setAttribute("aria-modal", "true");
        kumaOverlay.hidden = true;

        const card = document.createElement("div");
        card.className = "wallclock-kuma-card";

        kumaBadgeEl = document.createElement("div");
        kumaBadgeEl.className = "wallclock-kuma-badge";
        kumaBadgeEl.textContent = "DOWN ALARM";

        kumaTitleEl = document.createElement("div");
        kumaTitleEl.className = "wallclock-kuma-title";

        kumaListEl = document.createElement("div");
        kumaListEl.className = "wallclock-kuma-list";

        kumaHintEl = document.createElement("p");
        kumaHintEl.className = "wallclock-kuma-hint";

        const actions = document.createElement("div");
        actions.className = "wallclock-kuma-actions";

        kumaAckBtn = document.createElement("button");
        kumaAckBtn.type = "button";
        kumaAckBtn.className = "wallclock-kuma-btn";
        kumaAckBtn.textContent = "ACKNOWLEDGE";
        kumaAckBtn.addEventListener("click", async () => {
            if (kumaAckBusy) return;
            kumaAckBusy = true;
            kumaAckBtn.disabled = true;
            try {
                const response = await fetch("/api/uptime-kuma/acknowledge", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: "{}",
                });
                if (response.ok) {
                    window.__wallclockHasUnackedKumaDown = false;
                    if (kumaOverlay) kumaOverlay.hidden = true;
                    if (!window.location.pathname.endsWith("/monitoring.html")) {
                        window.location.assign("/monitoring.html");
                    }
                }
            } catch {
                // Mantiene visibile l'overlay per consentire un nuovo tentativo
            } finally {
                kumaAckBusy = false;
                if (kumaAckBtn) kumaAckBtn.disabled = false;
            }
        });

        actions.append(kumaAckBtn);
        card.append(kumaBadgeEl, kumaTitleEl, kumaListEl, kumaHintEl, actions);
        kumaOverlay.append(card);
        document.body.append(kumaOverlay);
    }

    async function pollKumaAlertsState() {
        try {
            const response = await fetch("/api/uptime-kuma/alerts", { cache: "no-store" });
            if (!response.ok) return;
            const data = await response.json();
            const unacked = Array.isArray(data.unacknowledged_down) ? data.unacknowledged_down : [];
            const hasUnacked = unacked.length > 0;
            window.__wallclockHasUnackedKumaDown = hasUnacked;

            if (hasUnacked) {
                if (typeof window.__wallclockHideScreensaver === "function") {
                    window.__wallclockHideScreensaver();
                }
                ensureKumaOverlayDom();
                const i18n = window.WallClockI18n;
                kumaBadgeEl.textContent = i18n ? i18n.t("kuma_overlay.badge") : "DOWN ALARM";
                kumaTitleEl.textContent = unacked.length === 1
                    ? (i18n ? i18n.t("kuma_overlay.title_one") : "Service offline")
                    : (i18n
                        ? i18n.t("kuma_overlay.title_other", { count: unacked.length })
                        : `${unacked.length} services offline`);
                kumaHintEl.textContent = i18n
                    ? i18n.t("kuma_overlay.hint")
                    : "Press Acknowledge to silence the alarm and open Monitoring.";
                kumaAckBtn.textContent = i18n ? i18n.t("kuma_overlay.acknowledge") : "ACKNOWLEDGE";

                kumaListEl.replaceChildren();
                const visible = unacked.slice(0, 4);
                visible.forEach(item => {
                    const row = document.createElement("div");
                    row.className = "wallclock-kuma-item";
                    row.textContent = item.name || item.id;
                    kumaListEl.append(row);
                });
                const extraCount = unacked.length - visible.length;
                if (extraCount > 0) {
                    const more = document.createElement("div");
                    more.className = "wallclock-kuma-more";
                    more.textContent = i18n
                        ? i18n.t("kuma_overlay.more_count", { count: extraCount })
                        : `+ ${extraCount} more`;
                    kumaListEl.append(more);
                }

                kumaOverlay.hidden = false;
            } else if (kumaOverlay && !kumaOverlay.hidden) {
                kumaOverlay.hidden = true;
            }
        } catch {
            // Ignora errori temporanei di rete
        }
    }

    pollKumaAlertsState();
    window.setInterval(pollKumaAlertsState, 2000);
}
