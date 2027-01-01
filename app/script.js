const $ = id => document.getElementById(id);
const i18n = window.WallClockI18n;
const t = (key, vars) => (i18n ? i18n.t(key, vars) : key);

const brightnessUrl = '/api/brightness';

$('settings-toggle').addEventListener('click', () => {
  $('settings-panel').classList.toggle('open');
});

// Apre automaticamente le impostazioni se richiesto da un'altra pagina
if (new URLSearchParams(window.location.search).has('settings')) {
  $('settings-panel').classList.add('open');
}

async function loadBrightness() {
  try {
    const response = await fetch(brightnessUrl, { cache: 'no-store' });
    if (!response.ok) throw new Error('Lettura luminosità non riuscita');
    const data = await response.json();
    $('brightness-slider').min = data.minimum;
    $('brightness-slider').max = data.maximum;
    $('brightness-slider').value = data.brightness;
    $('brightness-value').textContent =
      Math.round(data.brightness / data.maximum * 100) + '%';
  } catch (error) {
    $('brightness-value').textContent = t('common.unavailable');
  }
}

$('brightness-slider').addEventListener('change', async event => {
  const value = Number(event.target.value);
  try {
    const response = await fetch(brightnessUrl, {
      method: 'POST',
      body: String(value)
    });
    if (!response.ok) throw new Error('Regolazione non riuscita');
    const data = await response.json();
    const maximum = data.maximum || Number($('brightness-slider').max) || 255;
    $('brightness-value').textContent =
      Math.round(data.brightness / maximum * 100) + '%';
  } catch (error) {
    $('brightness-value').textContent = t('common.error');
  }
});

function applyClockSize(size) {
  const validSizes = ['small', 'medium', 'large'];
  if (!validSizes.includes(size)) size = 'large';

  $('clock').className = 'time clock-' + size;
  $('clock-size').value = size;
  localStorage.setItem('wallclock-clock-size', size);
}

const savedClockSize = localStorage.getItem('wallclock-clock-size') || 'large';
applyClockSize(savedClockSize);

$('clock-size').addEventListener('change', event => {
  applyClockSize(event.target.value);
});

const themeApi = '/api/theme-settings';

function applyEffectiveTheme(effective, mode) {
  const theme = effective === 'light' ? 'light' : 'dark';
  document.documentElement.dataset.theme = theme;
  localStorage.setItem('wallclock-theme', theme);
  if (mode) {
    localStorage.setItem('wallclock-theme-mode', mode);
    if ($('theme-mode')) $('theme-mode').value = mode;
  }
}

const savedTheme = localStorage.getItem('wallclock-theme');
const savedThemeMode = localStorage.getItem('wallclock-theme-mode') || (savedTheme === 'light' ? 'light' : 'dark');
applyEffectiveTheme(savedTheme === 'light' ? 'light' : 'dark', savedThemeMode);

if ($('theme-mode')) {
  $('theme-mode').addEventListener('change', async event => {
    const mode = event.target.value;
    try {
      const response = await fetch(themeApi, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mode })
      });
      if (!response.ok) throw new Error();
      const info = await response.json();
      applyEffectiveTheme(info.effective, info.mode);
    } catch {
      if (mode === 'dark' || mode === 'light') {
        applyEffectiveTheme(mode, mode);
      }
    }
  });
}

window.addEventListener('wallclock-theme-synced', event => {
  const info = event.detail;
  if (info && info.effective) {
    applyEffectiveTheme(info.effective, info.mode);
  }
});

// Selettore lingua nel pannello laterale rapido
const languageSelect = $('language-select');
if (languageSelect && i18n) {
  i18n.populateLanguageSelect(languageSelect);
  languageSelect.addEventListener('change', async event => {
    const code = event.target.value;
    try {
      await i18n.setLanguage(code);
    } catch {
      languageSelect.value = i18n.code;
    }
  });
}

window.addEventListener('wallclock-language-changed', () => {
  if (languageSelect && i18n) languageSelect.value = i18n.code;
  updateClock();
  updateData();
  updateDashboardAlarmBadge();
});


const displayApi = '/api/display-settings';

function updateDisplayMode() {
  const mode = document.querySelector('input[name="display-mode"]:checked')?.value;
  const always = mode === 'always';

  $('display-times').style.opacity = always ? '0.4' : '1';
  $('display-on-time').disabled = always;
  $('display-off-time').disabled = always;
}

async function loadDisplaySettings() {
  try {
    const response = await fetch(displayApi, { cache: 'no-store' });
    if (!response.ok) throw new Error('Errore di lettura');

    const settings = await response.json();

    $(settings.mode === 'always' ? 'display-always' : 'display-schedule').checked = true;
    $('display-on-time').value = settings.on_time || '07:00';
    $('display-off-time').value = settings.off_time || '22:00';

    updateDisplayMode();
  } catch (error) {
    $('display-status').textContent = t('dashboard.display_load_error');
  }
}

document.querySelectorAll('input[name="display-mode"]').forEach(radio => {
  radio.addEventListener('change', updateDisplayMode);
});

$('display-save').addEventListener('click', async () => {
  const mode = document.querySelector('input[name="display-mode"]:checked').value;
  const on_time = $('display-on-time').value;
  const off_time = $('display-off-time').value;

  if (mode === 'schedule' && (!on_time || !off_time || on_time === off_time)) {
    $('display-status').textContent = t('dashboard.display_diff_times');
    return;
  }

  $('display-save').disabled = true;
  $('display-status').textContent = t('common.saving');

  try {
    const response = await fetch(displayApi, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode, on_time, off_time })
    });

    const result = await response.json();
    if (!response.ok) throw new Error(result.error || t('dashboard.display_save_error'));

    $('display-status').textContent = t('dashboard.display_saved');
  } catch (error) {
    $('display-status').textContent = error.message || t('dashboard.display_save_error');
  } finally {
    $('display-save').disabled = false;
  }
});

loadDisplaySettings();

// Modale Impostazioni avanzate (carica settings.html?embed=1)
const advModal = $('advanced-settings-modal');
const advFrame = $('advanced-settings-frame');
const advOpen = $('advanced-settings-open');
const advClose = $('advanced-settings-close');

function openAdvancedSettings() {
  if (!advModal || !advFrame) return;
  $('settings-panel').classList.remove('open');
  advFrame.src = 'settings.html?embed=1&t=' + Date.now();
  advModal.hidden = false;
}

function closeAdvancedSettings() {
  if (!advModal || !advFrame) return;
  advModal.hidden = true;
  advFrame.src = 'about:blank';
  loadBrightness();
  loadDisplaySettings();
}

if (advOpen) advOpen.addEventListener('click', openAdvancedSettings);
if (advClose) advClose.addEventListener('click', closeAdvancedSettings);
if (advModal) {
  advModal.addEventListener('click', event => {
    if (event.target === advModal) closeAdvancedSettings();
  });
}

document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && advModal && !advModal.hidden) {
    closeAdvancedSettings();
  }
});

window.addEventListener('message', event => {
  if (event.origin !== window.location.origin || !event.data) return;
  if (event.data.type === 'wallclock-theme') {
    applyEffectiveTheme(event.data.value === 'light' ? 'light' : 'dark', event.data.mode);
  } else if (event.data.type === 'wallclock-clock-size') {
    applyClockSize(event.data.value);
  }
});

function dashboardWeatherSvg(icon, isDay) {
  const s = 'fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"';
  if (icon === 'clear') {
    return isDay
      ? `<svg viewBox="0 0 24 24" ${s}><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>`
      : `<svg viewBox="0 0 24 24" ${s}><path d="M21 12.8A9 9 0 1 1 11.2 3 7 7 0 0 0 21 12.8z"/></svg>`;
  }
  if (icon === 'rain') {
    return `<svg viewBox="0 0 24 24" ${s}><path d="M6.5 15h10.5a4 4 0 0 0 .5-8A5.5 5.5 0 0 0 6.7 8.5 3.5 3.5 0 0 0 6.5 15z"/><path d="M8 18.5l-1 2.5M12 18.5l-1 2.5M16 18.5l-1 2.5"/></svg>`;
  }
  if (icon === 'snow') {
    return `<svg viewBox="0 0 24 24" ${s}><path d="M6.5 14.5h10.5a4 4 0 0 0 .5-8A5.5 5.5 0 0 0 6.7 8 3.5 3.5 0 0 0 6.5 14.5z"/><circle cx="9" cy="18.5" r=".9"/><circle cx="15" cy="18.5" r=".9"/></svg>`;
  }
  if (icon === 'thunder') {
    return `<svg viewBox="0 0 24 24" ${s}><path d="M6.5 14.5h10.5a4 4 0 0 0 .5-8A5.5 5.5 0 0 0 6.7 8 3.5 3.5 0 0 0 6.5 14.5z"/><path d="M13 14.5l-2.5 4h3L11.5 22"/></svg>`;
  }
  if (icon === 'fog') {
    return `<svg viewBox="0 0 24 24" ${s}><path d="M4 10h16M3 14h18M5 18h14"/></svg>`;
  }
  return `<svg viewBox="0 0 24 24" ${s}><path d="M6.5 18h10.5a4 4 0 0 0 .5-8A5.5 5.5 0 0 0 6.7 11.5 3.5 3.5 0 0 0 6.5 18z"/></svg>`;
}

function updateClock() {
  const now = new Date();

  $('clock').textContent = i18n
    ? i18n.formatTime(now, { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : now.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false });

  $('date').textContent = i18n
    ? i18n.formatDate(now, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
    : now.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
}

async function updateData() {
  try {
    const response = await fetch('/data.json?t=' + Date.now(), {
      cache: 'no-store'
    });

    if (!response.ok) throw new Error('Data unavailable');

    const data = await response.json();
    const system = data.system || {};
    const network = data.network || {};

    const updated = data.updated_at;
    $('updated-at').textContent = updated
      ? t('common.updated_at', { time: i18n ? i18n.formatTime(updated) : new Date(updated).toLocaleTimeString() })
      : t('common.data_updated');

    $('temperature').textContent =
      system.temperature_c == null
        ? '--.- °C'
        : system.temperature_c.toFixed(1) + ' °C';

    $('cpu-load').textContent =
      system.cpu_load?.length
        ? system.cpu_load[0].toFixed(2)
        : '--';

    $('memory').textContent =
      system.memory?.used_percent == null
        ? '--%'
        : system.memory.used_percent.toFixed(1) + '%';

    $('network-dot').classList.toggle('offline', !network.online);
    $('network-label').textContent = t('header.network');
    $('network-label').title = i18n
      ? i18n.networkLabel(network)
      : (network.online ? 'ONLINE' : 'OFFLINE');

    // Badge discreto Meteo e Alba/Tramonto sulla Dashboard (cliccabili -> weather.html)
    const envRow = $('dashboard-env-row');
    const weatherBadge = $('dashboard-weather');
    const sunBadge = $('dashboard-sun');
    const weather = data.weather;
    let showWeather = false;
    let showSun = false;

    if (weatherBadge) {
      if (weather && weather.enabled && weather.available && weather.current) {
        const cur = weather.current;
        $('dashboard-weather-icon').innerHTML = dashboardWeatherSvg(cur.icon, cur.is_day);
        $('dashboard-weather-temp').textContent =
          cur.temperature_c != null ? `${cur.temperature_c.toFixed(1)} °C` : '--.- °C';
        const parts = [];
        const desc = i18n
          ? i18n.describeWmo(cur.weather_code, cur.description || '')
          : (cur.description || '');
        if (desc) parts.push(desc);
        if (weather.location?.name) parts.push(weather.location.name);
        $('dashboard-weather-meta').textContent = parts.join(' · ');
        weatherBadge.hidden = false;
        showWeather = true;
      } else {
        weatherBadge.hidden = true;
      }
    }

    if (sunBadge) {
      const sun = (weather && weather.sun && weather.sun.configured)
        ? weather.sun
        : (data.theme && data.theme.sun && data.theme.sun.configured ? data.theme.sun : null);
      if (sun && sun.sunrise_hm && sun.sunset_hm) {
        $('dashboard-sunrise').textContent = sun.sunrise_hm;
        $('dashboard-sunset').textContent = sun.sunset_hm;
        sunBadge.hidden = false;
        showSun = true;
      } else {
        sunBadge.hidden = true;
      }
    }

    if (envRow) {
      const showAlarm = $('dashboard-alarm') ? !$('dashboard-alarm').hidden : false;
      envRow.hidden = !(showWeather || showSun || showAlarm);
    }

    // Applica eventuale cambio tema automatico Alba-Tramonto dal collector
    if (data.theme && data.theme.effective) {
      applyEffectiveTheme(data.theme.effective, data.theme.mode);
    }

  } catch (error) {
    $('network-label').textContent = t('header.network');
    $('network-label').title = t('common.data_unavailable');
    $('network-dot').classList.add('offline');
    $('updated-at').textContent = t('common.update_error');
  }
}

function formatAlarmCountdown(totalSec) {
  const sec = Math.max(0, Math.floor(Number(totalSec) || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  if (h > 0) {
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

async function updateDashboardAlarmBadge() {
  const badge = $('dashboard-alarm');
  const textEl = $('dashboard-alarm-text');
  const envRow = $('dashboard-env-row');
  if (!badge || !textEl) return;

  try {
    const response = await fetch('/api/alarms/status', { cache: 'no-store' });
    if (!response.ok) return;
    const data = await response.json();
    const timer = data.timer;
    const snooze = data.snooze;
    const next = data.next_alarm;

    badge.classList.remove('is-timer');
    if (timer && (timer.status === 'running' || timer.status === 'paused')) {
      const prefix = timer.status === 'paused' ? '⏸ ' : '⏱ ';
      textEl.textContent = `${prefix}${formatAlarmCountdown(timer.remaining_seconds)}`;
      badge.href = 'alarms.html';
      badge.classList.add('is-timer');
      badge.hidden = false;
    } else if (snooze && snooze.remaining_seconds > 0) {
      textEl.textContent = t('dashboard.snooze_badge', { remaining: formatAlarmCountdown(snooze.remaining_seconds) });
      badge.href = 'alarms.html#alarms';
      badge.classList.add('is-timer');
      badge.hidden = false;
    } else if (next && next.time) {
      let dayLabel = next.day_label || '';
      if (typeof next.day_offset === 'number') {
        if (next.day_offset === 0) dayLabel = t('days.today');
        else if (next.day_offset === 1) dayLabel = t('days.tomorrow');
        else if (typeof next.weekday === 'number' && i18n) dayLabel = i18n.dayShort(next.weekday);
      }
      textEl.textContent = `${dayLabel} ${next.time}`;
      badge.href = 'alarms.html#alarms';
      badge.hidden = false;
    } else {
      badge.hidden = true;
    }

    if (envRow) {
      const showWeather = $('dashboard-weather') ? !$('dashboard-weather').hidden : false;
      const showSun = $('dashboard-sun') ? !$('dashboard-sun').hidden : false;
      envRow.hidden = !(showWeather || showSun || !badge.hidden);
    }
  } catch {
    // Mantiene stato precedente
  }
}

updateClock();
updateData();
updateDashboardAlarmBadge();
loadBrightness();
setInterval(updateClock, 250);
setInterval(updateData, 5000);
setInterval(updateDashboardAlarmBadge, 2000);
