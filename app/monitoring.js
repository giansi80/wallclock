document.documentElement.dataset.theme =
  localStorage.getItem("wallclock-theme") === "light" ? "light" : "dark";

const $ = id => document.getElementById(id);

const statusLabels = {
  up: 'Online',
  down: 'Offline',
  pending: 'In attesa',
  maintenance: 'Manutenzione',
  unknown: 'Sconosciuto'
};

function formatTime(value) {
  if (!value) return 'Non disponibile';

  const parsed = new Date(value.replace(' ', 'T'));

  return Number.isNaN(parsed.getTime())
    ? value
    : parsed.toLocaleString('it-IT');
}

function createMonitorCard(service) {
  const status = statusLabels[service.status]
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
          ${statusLabels[status]}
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
        Ultimo controllo: ${escapeHtml(formatTime(service.last_check))}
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
      ? `Aggiornato alle ${new Date(data.updated_at).toLocaleTimeString('it-IT')}`
      : 'Dati aggiornati';

    $('network-dot').classList.toggle('offline', !network.online);
    const netOnlineLabel = network.type === 'wifi'
      ? 'WI-FI ONLINE'
      : (network.type === 'network' ? 'RETE ONLINE' : 'ETHERNET ONLINE');
    $('network-label').textContent =
      network.online ? netOnlineLabel : 'RETE ASSENTE';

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
        $('monitoring-source-time').textContent = 'Monitoraggio disabilitato';
        setupTitleEl.textContent = 'Monitoraggio Uptime Kuma disabilitato';
        setupSubtitleEl.innerHTML =
          'Il monitoraggio e gli allarmi sonori <strong>PENDING</strong> / <strong>DOWN</strong> sono attualmente disattivati. '
          + 'Puoi riattivarli in qualsiasi momento dalle Impostazioni avanzate.';
      } else {
        $('monitoring-source-time').textContent = 'Monitoraggio non configurato';
        setupTitleEl.textContent = 'Monitoraggio Uptime Kuma non configurato';
        setupSubtitleEl.innerHTML =
          'Questa sezione è facoltativa. Per attivarla è necessario un server Uptime Kuma '
          + 'raggiungibile da WallClock con una <strong>Status Page pubblica</strong>.';
      }
      return;
    }

    setupEl.hidden = true;
    summaryEl.hidden = false;
    servicesEl.hidden = false;

    $('monitoring-source-time').textContent =
      kuma?.fetched_at
        ? `Dati Kuma: ${formatTime(kuma.fetched_at)}`
        : 'Dati Kuma non disponibili';

    const services = kuma?.services || [];
    const online = services.filter(service => service.status === 'up').length;
    const problems = services.length - online;

    $('kuma-total').textContent = services.length;
    $('kuma-up').textContent = online;
    $('kuma-problems').textContent = problems;

    warning.hidden = false;

    if (data.uptime_kuma_error) {
      warning.textContent =
        `Attenzione: aggiornamento Uptime Kuma non riuscito. ${data.uptime_kuma_error}`;
    } else if (!kuma?.available) {
      warning.textContent = 'Uptime Kuma non è attualmente raggiungibile.';
    } else {
      warning.hidden = true;
      warning.textContent = '';
    }

    servicesEl.innerHTML = services.length
      ? services.map(createMonitorCard).join('')
      : '<div class="monitoring-empty">Nessun monitor disponibile.</div>';

  } catch (error) {
    $('network-label').textContent = 'DATI NON DISPONIBILI';
    $('network-dot').classList.add('offline');
    $('updated-at').textContent = 'Errore aggiornamento';

    $('kuma-setup').hidden = true;
    $('kuma-summary').hidden = false;
    $('kuma-services').hidden = false;

    $('kuma-warning').hidden = false;
    $('kuma-warning').textContent =
      'Impossibile leggere i dati di monitoraggio. Riprovo automaticamente.';

    $('kuma-services').innerHTML =
      '<div class="monitoring-empty">Dati temporaneamente non disponibili.</div>';
  }
}

updateMonitoring();
setInterval(updateMonitoring, 5000);
