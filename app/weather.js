"use strict";

document.documentElement.dataset.theme =
  localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const $ = id => document.getElementById(id);

function weatherIconSvg(icon, isDay = true) {
  const stroke = 'fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"';
  if (icon === "clear") {
    if (!isDay) {
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>`;
    }
    return `<svg viewBox="0 0 24 24" ${stroke}><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>`;
  }
  if (icon === "partly-cloudy") {
    if (!isDay) {
      return `<svg viewBox="0 0 24 24" ${stroke}><path d="M12 4a6 6 0 0 0 7 7"/><path d="M6.5 19h10a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.2 12.5 3.5 3.5 0 0 0 6.5 19z"/></svg>`;
    }
    return `<svg viewBox="0 0 24 24" ${stroke}><path d="M12 3v1.5M5.6 5.6l1.1 1.1M18.4 5.6l-1.1 1.1M3 12h1.5"/><path d="M9.5 10.5a3.5 3.5 0 1 1 5.9-2.2"/><path d="M6.5 19h10.5a3.5 3.5 0 0 0 .4-6.98A5 5 0 0 0 7.7 13 3 3 0 0 0 6.5 19z"/></svg>`;
  }
  if (icon === "fog") {
    return `<svg viewBox="0 0 24 24" ${stroke}><path d="M4 10h16M3 14h18M5 18h14"/></svg>`;
  }
  if (icon === "rain") {
    return `<svg viewBox="0 0 24 24" ${stroke}><path d="M6.5 15h10.5a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.7 8.5 3.5 3.5 0 0 0 6.5 15z"/><path d="M8 18.5l-1 2.5M12 18.5l-1 2.5M16 18.5l-1 2.5"/></svg>`;
  }
  if (icon === "snow") {
    return `<svg viewBox="0 0 24 24" ${stroke}><path d="M6.5 14.5h10.5a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.7 8 3.5 3.5 0 0 0 6.5 14.5z"/><circle cx="8.5" cy="18.5" r=".9"/><circle cx="12" cy="19.5" r=".9"/><circle cx="15.5" cy="18.5" r=".9"/></svg>`;
  }
  if (icon === "thunder") {
    return `<svg viewBox="0 0 24 24" ${stroke}><path d="M6.5 14.5h10.5a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.7 8 3.5 3.5 0 0 0 6.5 14.5z"/><path d="M13 14.5l-2.5 4h3L11.5 22"/></svg>`;
  }
  return `<svg viewBox="0 0 24 24" ${stroke}><path d="M6.5 18h10.5a4 4 0 0 0 .5-7.97A5.5 5.5 0 0 0 6.7 11.5 3.5 3.5 0 0 0 6.5 18z"/></svg>`;
}

function formatDayName(dateStr, index) {
  if (index === 0) return "Oggi";
  const parsed = new Date(`${dateStr}T12:00:00`);
  if (Number.isNaN(parsed.getTime())) return dateStr;
  return parsed.toLocaleDateString("it-IT", { weekday: "short", day: "numeric" });
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[ch]);
}

async function updateWeather() {
  try {
    const response = await fetch("/data.json?t=" + Date.now(), { cache: "no-store" });
    if (!response.ok) throw new Error("Dati non disponibili");

    const data = await response.json();
    const network = data.network || {};
    const weather = data.weather;

    $("updated-at").textContent = data.updated_at
      ? `Aggiornato alle ${new Date(data.updated_at).toLocaleTimeString("it-IT")}`
      : "Dati aggiornati";

    $("network-dot").classList.toggle("offline", !network.online);
    const netOnlineLabel = network.type === "wifi"
      ? "WI-FI ONLINE"
      : (network.type === "network" ? "RETE ONLINE" : "ETHERNET ONLINE");
    $("network-label").textContent = network.online ? netOnlineLabel : "RETE ASSENTE";

    const setupEl = $("weather-setup");
    const contentEl = $("weather-content");
    const warningEl = $("weather-warning");

    if (!weather || !weather.enabled || !weather.configured) {
      contentEl.hidden = true;
      warningEl.hidden = true;
      setupEl.hidden = false;

      if (weather && !weather.enabled && weather.location?.label) {
        $("weather-location-subtitle").textContent = weather.location.label;
        $("weather-source-time").textContent = "Meteo disabilitato";
        $("weather-setup-title").textContent = "Meteo locale disabilitato";
        $("weather-setup-subtitle").innerHTML =
          `La località salvata è <strong>${escapeHtml(weather.location.label)}</strong>. `
          + "Puoi riattivare il Meteo locale in qualsiasi momento dalle Impostazioni avanzate.";
      } else {
        $("weather-location-subtitle").textContent = "Open-Meteo · Modulo facoltativo";
        $("weather-source-time").textContent = "Meteo non configurato";
        $("weather-setup-title").textContent = "Meteo locale non configurato";
        $("weather-setup-subtitle").innerHTML =
          "Questa sezione è facoltativa e utilizza il servizio gratuito <strong>Open-Meteo</strong> "
          + "senza alcuna API key né registrazione.";
      }
      return;
    }

    setupEl.hidden = true;
    $("weather-location-subtitle").textContent =
      weather.location?.label || weather.location?.name || "Località configurata";

    $("weather-source-time").textContent = weather.fetched_at
      ? `Dati meteo: ${new Date(weather.fetched_at).toLocaleTimeString("it-IT", { hour: "2-digit", minute: "2-digit" })}`
      : "In attesa di dati meteo...";

    if (data.weather_error) {
      warningEl.hidden = false;
      warningEl.textContent = `Attenzione: aggiornamento meteo non riuscito (${data.weather_error}).`;
    } else if (!weather.available) {
      warningEl.hidden = false;
      warningEl.textContent = "Caricamento dei dati meteo da Open-Meteo in corso...";
    } else {
      warningEl.hidden = true;
      warningEl.textContent = "";
    }

    if (!weather.available || !weather.current) {
      contentEl.hidden = true;
      return;
    }

    contentEl.hidden = false;
    const cur = weather.current;
    const sun = weather.sun || {};

    $("weather-hero-icon").innerHTML = weatherIconSvg(cur.icon, cur.is_day);
    $("weather-temp").textContent =
      cur.temperature_c != null ? `${cur.temperature_c.toFixed(1)} °C` : "--.- °C";
    $("weather-desc").textContent = cur.description || "--";

    const minTxt = cur.temp_min_c != null ? `${cur.temp_min_c.toFixed(1)}°` : "--°";
    const maxTxt = cur.temp_max_c != null ? `${cur.temp_max_c.toFixed(1)}°` : "--°";
    const appTxt = cur.apparent_c != null ? `${cur.apparent_c.toFixed(1)}°` : "--°";
    $("weather-minmax").textContent = `Min ${minTxt} · Max ${maxTxt} · Percepita ${appTxt}`;

    $("weather-sunrise").textContent = sun.sunrise_hm || "--:--";
    $("weather-sunset").textContent = sun.sunset_hm || "--:--";

    $("weather-humidity").textContent =
      cur.humidity_percent != null ? `${cur.humidity_percent}%` : "--%";
    $("weather-wind").textContent = cur.wind_kmh != null
      ? `${cur.wind_kmh.toFixed(1)} km/h${cur.wind_direction ? " " + cur.wind_direction : ""}`
      : "-- km/h";
    $("weather-pressure").textContent =
      cur.pressure_hpa != null ? `${Math.round(cur.pressure_hpa)} hPa` : "-- hPa";
    $("weather-precip").textContent =
      cur.precipitation_mm != null ? `${cur.precipitation_mm.toFixed(1)} mm` : "0.0 mm";

    const hourly = Array.isArray(weather.hourly) ? weather.hourly : [];
    $("weather-hourly").innerHTML = hourly.map(item => `
      <div class="hourly-card">
        <span class="hourly-time">${escapeHtml(item.hour)}</span>
        <div class="hourly-icon" aria-hidden="true">${weatherIconSvg(item.icon, item.is_day)}</div>
        <span class="hourly-temp">${item.temperature_c != null ? `${item.temperature_c.toFixed(0)}°` : "--"}</span>
        <span class="hourly-rain">${item.precipitation_prob != null ? `${item.precipitation_prob}%` : ""}</span>
      </div>
    `).join("");

    const daily = Array.isArray(weather.daily) ? weather.daily : [];
    $("weather-daily").innerHTML = daily.map((day, idx) => `
      <div class="daily-card">
        <span class="daily-day">${escapeHtml(formatDayName(day.date, idx))}</span>
        <div class="daily-icon" aria-hidden="true">${weatherIconSvg(day.icon, true)}</div>
        <span class="daily-desc">${escapeHtml(day.description)}</span>
        <span class="daily-temps">
          ${day.temp_max_c != null ? `${day.temp_max_c.toFixed(0)}°` : "--"}
          <span class="min">/ ${day.temp_min_c != null ? `${day.temp_min_c.toFixed(0)}°` : "--"}</span>
        </span>
        <span class="daily-rain">${day.precipitation_prob != null ? `💧 ${day.precipitation_prob}%` : ""}</span>
      </div>
    `).join("");

  } catch (error) {
    $("network-label").textContent = "DATI NON DISPONIBILI";
    $("network-dot").classList.add("offline");
    $("updated-at").textContent = "Errore aggiornamento";
    $("weather-warning").hidden = false;
    $("weather-warning").textContent = "Impossibile leggere i dati meteo. Riprovo automaticamente.";
  }
}

updateWeather();
setInterval(updateWeather, 15000);
