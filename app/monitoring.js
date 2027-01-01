document.documentElement.dataset.theme =
  localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const $ = id => document.getElementById(id);
const i18n = window.WallClockI18n;
const t = (key, vars) => (i18n ? i18n.t(key, vars) : key);

const KNOWN_STATUSES = ['up', 'down', 'pending', 'maintenance', 'unknown'];

function getStatusLabel(status) {
  const key = KNOWN_STATUSES.includes(status) ? status : 'unknown';
  return t(`monitoring.status_${key}`);
}

function formatTime(value) {
  if (!value) return t('common.unavailable');

  const parsed = new Date(value.replace(' ', 'T'));

  return Number.isNaN(parsed.getTime())
    ? value
    : (i18n ? i18n.formatDateTime(parsed) : parsed.toLocaleString());
}

function createMonitorCard(service) {
  const status = KNOWN_STATUSES.includes(service.status)
    ? service.status
    : 'unknown';

  const ping = service.ping_ms == null
    ? '--'
    : `${service.ping_ms} ms`;

  const uptime = service.uptime_24h == null
    ? '--'
    : `${Number(service.uptime_24h).toFixed(2)}%`;

  return `
    <article class="monitor-card">
      <div class="monitor-card-heading">
        <div>
          <div class="monitor-name">${escapeHtml(service.name)}</div>
          <div class="monitor-type">${escapeHtml(service.type || 'Monitor')}</div>
        </div>
        <span class="monitor-status ${status}">
          ${escapeHtml(getStatusLabel(status))}
        </span>
      </div>

      <div class="monitor-metrics">
        <div>
          <span class="monitor-metric-label">PING</span>
          <strong class="monitor-metric-value">${ping}</strong>
        </div>
        <div>
          <span class="monitor-metric-label">UPTIME · 24H</span>
          <strong class="monitor-metric-value">${uptime}</strong>
        </div>
      </div>

      <div class="monitor-last-check">
        ${escapeHtml(t('monitoring.last_check', { time: formatTime(service.last_check) }))}
      </div>
    </article>
  `;
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, char => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  })[char]);
}

async function updateMonitoring() {
  try {
    const response = await fetch('/data.json?t=' + Date.now(), {
      cache: 'no-store'
    });

    if (!response.ok) throw new Error('Dati non disponibili');

    const data = await response.json();
    const network = data.network || {};
    const kuma = data.uptime_kuma;
    const summaryEl = $('kuma-summary');
    const setupEl = $('kuma-setup');
    const setupTitleEl = $('kuma-setup-title');
    const setupSubtitleEl = $('kuma-setup-subtitle');
    const servicesEl = $('kuma-services');
    const warning = $('kuma-warning');

    $('updated-at').textContent = data.updated_at
      ? t('common.updated_at', { time: i18n ? i18n.formatTime(data.updated_at) : new Date(data.updated_at).toLocaleTimeString() })
      : t('common.data_updated');

    $('network-dot').classList.toggle('offline', !network.online);
    $('network-label').textContent = t('header.network');
    $('network-label').title = i18n
      ? i18n.networkLabel(network)
      : (network.online ? 'ONLINE' : 'OFFLINE');

    // Retrocompatibilità: se il payload non contiene ancora enabled/configured, deduce da available
    const isEnabled = kuma && typeof kuma.enabled === 'boolean' ? kuma.enabled : true;
    const isConfigured = kuma && typeof kuma.configured === 'boolean'
      ? kuma.configured
      : Boolean(kuma?.available || (kuma?.services || []).length);

    if (!isEnabled || !isConfigured) {
      summaryEl.hidden = true;
      servicesEl.hidden = true;
      warning.hidden = true;
      warning.textContent = '';
      setupEl.hidden = false;

      if (!isEnabled) {
        $('monitoring-source-time').textContent = t('monitoring.source_disabled');
        setupTitleEl.textContent = t('monitoring.setup_title_disabled');
        setupSubtitleEl.innerHTML = t('monitoring.setup_subtitle_disabled_html');
      } else {
        $('monitoring-source-time').textContent = t('monitoring.source_unconfigured');
        setupTitleEl.textContent = t('monitoring.setup_title_unconfigured');
        setupSubtitleEl.innerHTML = t('monitoring.setup_subtitle_unconfigured_html');
      }
      return;
    }

    setupEl.hidden = true;
    summaryEl.hidden = false;
    servicesEl.hidden = false;

    $('monitoring-source-time').textContent =
      kuma?.fetched_at
        ? t('monitoring.source_time', { time: formatTime(kuma.fetched_at) })
        : t('monitoring.source_unavailable');

    const services = kuma?.services || [];
    const online = services.filter(service => service.status === 'up').length;
    const problems = services.length - online;

    $('kuma-total').textContent = services.length;
    $('kuma-up').textContent = online;
    $('kuma-problems').textContent = problems;

    warning.hidden = false;

    if (data.uptime_kuma_error) {
      warning.textContent = t('monitoring.warning_update_failed', { error: data.uptime_kuma_error });
    } else if (!kuma?.available) {
      warning.textContent = t('monitoring.warning_unreachable');
    } else {
      warning.hidden = true;
      warning.textContent = '';
    }

    servicesEl.innerHTML = services.length
      ? services.map(createMonitorCard).join('')
      : `<div class="monitoring-empty">${escapeHtml(t('monitoring.empty'))}</div>`;

  } catch (error) {
    $('network-label').textContent = t('header.network');
    $('network-label').title = t('common.data_unavailable');
    $('network-dot').classList.add('offline');
    $('updated-at').textContent = t('common.update_error');

    $('kuma-setup').hidden = true;
    $('kuma-summary').hidden = false;
    $('kuma-services').hidden = false;

    $('kuma-warning').hidden = false;
    $('kuma-warning').textContent = t('monitoring.warning_read_error');

    $('kuma-services').innerHTML =
      `<div class="monitoring-empty">${escapeHtml(t('monitoring.temp_unavailable'))}</div>`;
  }
}

window.addEventListener('wallclock-language-changed', updateMonitoring);
updateMonitoring();
setInterval(updateMonitoring, 5000);
