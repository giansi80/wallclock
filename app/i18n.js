"use strict";

// Helper centralizzato di localizzazione (i18n) per tutte le pagine WallClock.
// Usa il dizionario iniettato lato server in window.__WALLCLOCK_I18N__ per evitare
// qualsiasi sfarfallio al caricamento, e supporta il cambio lingua immediato via API.
(function () {
    const initial = window.__WALLCLOCK_I18N__ || {
        code: "en",
        name: "English",
        native_name: "English",
        locale: "en-GB",
        available: [{ code: "en", name: "English", native_name: "English", locale: "en-GB" }],
        messages: {},
    };

    const LEGACY_WIND_MAP = {
        SO: "SW",
        O: "W",
        NO: "NW",
    };

    function lookup(messages, key) {
        if (!messages || !key) return null;
        let current = messages;
        const parts = String(key).split(".");
        for (let i = 0; i < parts.length; i++) {
            if (current && typeof current === "object" && Object.prototype.hasOwnProperty.call(current, parts[i])) {
                current = current[parts[i]];
            } else {
                return null;
            }
        }
        return typeof current === "string" ? current : null;
    }

    const i18n = {
        code: initial.code || "en",
        name: initial.name || "English",
        native_name: initial.native_name || "English",
        locale: initial.locale || "en-GB",
        available: Array.isArray(initial.available) ? initial.available : [],
        messages: initial.messages || {},

        t(key, vars = null) {
            let text = lookup(this.messages, key);
            if (text === null) return String(key);
            if (vars && typeof vars === "object") {
                Object.keys(vars).forEach((name) => {
                    const val = vars[name] == null ? "" : String(vars[name]);
                    text = text.split(`{${name}}`).join(val);
                });
            }
            return text;
        },

        apply(root = document) {
            if (document.documentElement) {
                document.documentElement.lang = this.code;
            }
            if (!root || typeof root.querySelectorAll !== "function") return;

            root.querySelectorAll("[data-i18n]").forEach((el) => {
                const key = el.getAttribute("data-i18n");
                if (key) el.textContent = this.t(key);
            });

            root.querySelectorAll("[data-i18n-html]").forEach((el) => {
                const key = el.getAttribute("data-i18n-html");
                if (key) el.innerHTML = this.t(key);
            });

            root.querySelectorAll("[data-i18n-title]").forEach((el) => {
                const key = el.getAttribute("data-i18n-title");
                if (key) el.setAttribute("title", this.t(key));
            });

            root.querySelectorAll("[data-i18n-aria]").forEach((el) => {
                const key = el.getAttribute("data-i18n-aria");
                if (key) el.setAttribute("aria-label", this.t(key));
            });

            root.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
                const key = el.getAttribute("data-i18n-placeholder");
                if (key) el.setAttribute("placeholder", this.t(key));
            });
        },

        applyBundle(bundle, notifyParent = false) {
            if (!bundle || typeof bundle !== "object") return;
            this.code = bundle.code || this.code;
            this.name = bundle.name || this.name;
            this.native_name = bundle.native_name || this.native_name;
            this.locale = bundle.locale || this.locale;
            if (Array.isArray(bundle.available)) {
                this.available = bundle.available;
            }
            if (bundle.messages && typeof bundle.messages === "object") {
                this.messages = bundle.messages;
            }
            window.__WALLCLOCK_I18N__ = bundle;
            this.apply(document);

            if (notifyParent && window.parent && window.parent !== window) {
                try {
                    window.parent.postMessage(
                        { type: "wallclock-language", bundle },
                        window.location.origin
                    );
                } catch {
                    // Ignora se il frame parent non è accessibile
                }
            }

            window.dispatchEvent(new CustomEvent("wallclock-language-changed", { detail: bundle }));
        },

        populateLanguageSelect(selectEl) {
            if (!selectEl) return;
            selectEl.replaceChildren();
            const langs = this.available.length
                ? this.available
                : [{ code: this.code, native_name: this.native_name }];
            langs.forEach((lang) => {
                const opt = document.createElement("option");
                opt.value = lang.code;
                opt.textContent = lang.native_name || lang.name || lang.code.toUpperCase();
                selectEl.append(opt);
            });
            selectEl.value = this.code;
        },

        async setLanguage(code) {
            const response = await fetch("/api/language-settings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ code }),
                cache: "no-store",
            });
            let result;
            try {
                result = await response.json();
            } catch {
                throw new Error(this.t("errors.invalid_server_response"));
            }
            if (!response.ok || result.ok === false) {
                throw new Error(result.error || `HTTP ${response.status}`);
            }
            if (result.bundle) {
                this.applyBundle(result.bundle, true);
            }
            return result;
        },

        formatTime(dateObj, options = {}) {
            const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
            if (Number.isNaN(d.getTime())) return "--:--";
            return d.toLocaleTimeString(this.locale, { hour12: false, ...options });
        },

        formatDate(dateObj, options = {}) {
            const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
            if (Number.isNaN(d.getTime())) return "";
            return d.toLocaleDateString(this.locale, options);
        },

        formatDateTime(dateObj) {
            const d = dateObj instanceof Date ? dateObj : new Date(dateObj);
            if (Number.isNaN(d.getTime())) return this.t("common.unavailable");
            return d.toLocaleString(this.locale, { hour12: false });
        },

        formatUptime(seconds, fallback = "--") {
            const total = Number(seconds);
            if (!Number.isFinite(total) || total < 0) return fallback || "--";
            const sec = Math.floor(total);
            const days = Math.floor(sec / 86400);
            const hours = Math.floor((sec % 86400) / 3600);
            const minutes = Math.floor((sec % 3600) / 60);

            const parts = [];
            if (days > 0) {
                parts.push(this.t(days === 1 ? "units.day_one" : "units.day_other", { count: days }));
            }
            if (hours > 0) {
                parts.push(this.t(hours === 1 ? "units.hour_one" : "units.hour_other", { count: hours }));
            }
            if (minutes > 0 || parts.length === 0) {
                parts.push(this.t(minutes === 1 ? "units.minute_one" : "units.minute_other", { count: minutes }));
            }
            return parts.join(", ");
        },

        describeWmo(code, fallback = "") {
            if (code !== null && code !== undefined && code !== "") {
                const key = `wmo.${String(code)}`;
                const translated = lookup(this.messages, key);
                if (translated !== null) return translated;
            }
            return fallback || this.t("wmo.unknown");
        },

        windDirection(code) {
            if (!code) return "";
            const canonical = LEGACY_WIND_MAP[String(code).toUpperCase()] || String(code).toUpperCase();
            const translated = lookup(this.messages, `wind.${canonical}`);
            return translated !== null ? translated : canonical;
        },

        networkLabel(network) {
            if (!network || !network.online) {
                return this.t("header.net_offline");
            }
            if (network.type === "wifi") return this.t("header.net_wifi_online");
            if (network.type === "network") return this.t("header.net_generic_online");
            return this.t("header.net_ethernet_online");
        },

        dayShort(dayIndex) {
            const key = `days.short_${dayIndex}`;
            const val = lookup(this.messages, key);
            return val !== null ? val : "";
        },
    };

    window.WallClockI18n = i18n;
    window.t = (key, vars) => i18n.t(key, vars);

    // Sincronizzazione cambio lingua tra iframe Impostazioni avanzate e Dashboard parent
    window.addEventListener("message", (event) => {
        if (event.origin !== window.location.origin || !event.data) return;
        if (event.data.type === "wallclock-language" && event.data.bundle) {
            i18n.applyBundle(event.data.bundle, false);
        }
    });

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", () => i18n.apply(document));
    } else {
        i18n.apply(document);
    }
})();
