'use strict';

const $ = id => document.getElementById(id);
const i18n = window.WallClockI18n;
const t = (key, vars) => (i18n ? i18n.t(key, vars) : key);

document.documentElement.dataset.theme =
  localStorage.getItem('wallclock-theme') === 'light' ? 'light' : 'dark';

function setText(id, value) {
  $(id).textContent = value ?? '--';
}

function formatBytes(bytes) {
  if (!Number.isFinite(Number(bytes))) return '--';
  const gb = Number(bytes) / (1024 ** 3);
  return `${gb.toFixed(1)} GB`;
}

function statusClass(status) {
  if (['active', 'completed', 'up', 'running', 'success'].includes(status)) {
    return 'good';
  }
  if (['scheduled', 'ready', 'activating'].includes(status)) {
    return 'info';
  }
  if (['failed', 'down', 'error', 'inactive'].includes(status)) {
    return 'bad';
  }
  return 'neutral';
}

function statusLabel(status) {
  const known = [
    'active', 'completed', 'scheduled', 'activating', 'ready',
    'up', 'down', 'failed', 'inactive', 'running', 'success'
  ];
  if (known.includes(status)) {
    return t(`diagnostics.status_${status}`);
  }
  return status || t('diagnostics.status_unknown');
}

function renderHardware(d, system) {
  const h = d.hardware || {};
  const s = d.software || {};
  const disks = Array.isArray(d.storage) ? d.storage : [];
  const n = d.network || {};

  setText('hardware-model', h.model);
  setText('hardware-host', t('diagnostics.hostname', { value: h.hostname || '--' }));
  setText('hardware-arch', t('diagnostics.architecture', { value: h.architecture || '--' }));

  const temperature = Number(system?.temperature_c);
  setText('hardware-temperature',
    Number.isFinite(temperature) ? `${temperature.toFixed(1)} °C` : '--');

  const frequency = Number(system?.cpu_frequency_mhz);
  setText('hardware-frequency',
    Number.isFinite(frequency) ? `${frequency} MHz` : '--');

  const memory = system?.memory || {};
  const usedMemory = Number(memory.used_mb);
  const totalMemory = Number(memory.total_mb);
  const availableMemory = Number(memory.available_mb);
  const memoryPercent = Number(memory.used_percent);

  setText('hardware-memory',
    Number.isFinite(memoryPercent) ? `${memoryPercent.toFixed(1)}%` : '--');
  setText('hardware-memory-detail',
    Number.isFinite(usedMemory) && Number.isFinite(totalMemory) &&
    Number.isFinite(availableMemory)
      ? t('diagnostics.ram_detail', { used: usedMemory, free: availableMemory, total: totalMemory })
      : '--');

  const load = system?.cpu_load;
  setText('hardware-load',
    Array.isArray(load) && load.length >= 3
      ? load.slice(0, 3).map(value => Number(value).toFixed(2)).join(' · ')
      : '--');

  const throttling = system?.throttling;
  const currentElement = $('hardware-throttling-current');
  const historyElement = $('hardware-throttling-history');

  if (!throttling?.available) {
    currentElement.textContent = t('diagnostics.throttling_unavailable');
    currentElement.className = 'diag-detail neutral';
    historyElement.textContent = t('diagnostics.throttling_history_unavailable');
    historyElement.className = 'diag-detail';
  } else {
    const labels = {
      undervoltage: t('diagnostics.throttling_undervoltage'),
      frequency_capped: t('diagnostics.throttling_freq_capped'),
      throttled: t('diagnostics.throttling_throttled'),
      soft_temperature_limit: t('diagnostics.throttling_soft_temp')
    };

    const active = Object.entries(throttling.current || {})
      .filter(([, value]) => value)
      .map(([key]) => labels[key] || key);

    const historical = Object.entries(throttling.historical || {})
      .filter(([, value]) => value)
      .map(([key]) => labels[key] || key);

    currentElement.textContent = active.length
      ? t('diagnostics.throttling_active', { items: active.join(', ') })
      : t('diagnostics.throttling_ok');
    currentElement.className = `diag-detail ${active.length ? 'bad' : 'good'}`;

    historyElement.textContent = historical.length
      ? t('diagnostics.throttling_history', { items: historical.join(', ') })
      : t('diagnostics.throttling_history_ok');
    historyElement.className = `diag-detail ${historical.length ? 'neutral' : 'good'}`;
  }

  setText('software-os', s.os);
  setText('software-kernel', t('diagnostics.kernel', { value: s.kernel || '--' }));
  setText('software-python', t('diagnostics.python', { value: s.python || '--' }));
  const uptimeText = i18n
    ? i18n.formatUptime(s.uptime_seconds, s.uptime_human || '--')
    : (s.uptime_human || '--');
  setText('software-uptime', t('diagnostics.uptime', { value: uptimeText }));

  const rootDisk = disks.find(disk => disk.mountpoint === '/');
  const usedPercent = Number(rootDisk?.used_percent);

  setText('storage-used',
    rootDisk?.mounted && Number.isFinite(usedPercent)
      ? t('diagnostics.storage_used_pct', { percent: usedPercent.toFixed(1) })
      : '--');

  setText('storage-detail',
    rootDisk?.mounted
      ? t('diagnostics.storage_detail', {
          used: formatBytes(rootDisk.used_bytes),
          free: formatBytes(rootDisk.free_bytes),
          total: formatBytes(rootDisk.total_bytes)
        })
      : t('diagnostics.storage_unavailable'));

  $('storage-bar-fill').style.width =
    `${Math.max(0, Math.min(100, Number.isFinite(usedPercent) ? usedPercent : 0))}%`;

  const storageList = $('storage-mounts');

  if (storageList) {
    storageList.replaceChildren();

    disks.forEach(disk => {
      const row = document.createElement('div');
      row.className = 'storage-mount-row';

      const name = document.createElement('div');
      name.className = 'storage-mount-name';
      name.textContent = disk.mountpoint;

      const detail = document.createElement('div');
      detail.className = 'storage-mount-detail';

      detail.textContent = disk.mounted
        ? t('diagnostics.storage_detail', {
            used: formatBytes(disk.used_bytes),
            free: formatBytes(disk.free_bytes),
            total: formatBytes(disk.total_bytes)
          })
        : t('diagnostics.storage_not_mounted');

      row.append(name, detail);
      storageList.appendChild(row);
    });
  }

  setText('network-interface', t('diagnostics.net_interface', { value: n.interface || '--' }));
  setText('network-speed',
    t('diagnostics.net_speed', { value: n.speed_mbps ? `${n.speed_mbps} Mbps` : '--' }));
  setText('network-mac', t('diagnostics.net_mac', { value: n.mac || '--' }));

  const gw4 = n.gateway_ipv4?.address || '--';
  const gw6 = n.gateway_ipv6?.address || '--';
  const gateways = [gw4, gw6].filter(value => value !== '--');
  setText('network-gateway',
    t('diagnostics.net_gateway', { value: gateways.length ? gateways.join(' · ') : '--' }));

  const network = system?.network || {};
  const ipv4 = Array.isArray(network.ipv4) ? network.ipv4 : [];
  const ipv6 = Array.isArray(network.ipv6) ? network.ipv6 : [];

  setText('network-ipv4',
    t('diagnostics.net_ipv4', { value: ipv4.length ? ipv4.join(', ') : '--' }));
  setText('network-ipv6',
    t('diagnostics.net_ipv6', { value: ipv6.length ? ipv6.join(', ') : '--' }));
}

function renderRebootStatus(reboot) {
  const statusElement = $('software-reboot');
  const packagesElement = $('software-reboot-packages');

  if (!reboot || typeof reboot.required !== 'boolean') {
    statusElement.textContent = t('diagnostics.reboot_unavailable');
    packagesElement.hidden = true;
    packagesElement.textContent = '';
    return;
  }

  statusElement.textContent =
    t('diagnostics.reboot_required', { value: reboot.required ? t('common.yes') : t('common.no') });

  if (!reboot.required) {
    packagesElement.hidden = true;
    packagesElement.textContent = '';
    return;
  }

  const packages = Array.isArray(reboot.packages)
    ? reboot.packages.filter(
        item => typeof item === 'string' && item.trim()
      )
    : [];

  packagesElement.textContent = packages.length
    ? t('diagnostics.reboot_packages', { packages: packages.join(', ') })
    : t('diagnostics.reboot_packages_unspecified');

  packagesElement.hidden = false;
}

function renderAptRepositories(repositories) {
  const container = $('apt-repositories');
  const summary = $('apt-repository-summary');

  container.replaceChildren();

  if (!Array.isArray(repositories)) {
    summary.textContent = t('common.unavailable');

    const empty = document.createElement('div');
    empty.className = 'diag-empty';
    empty.textContent = t('diagnostics.apt_unavailable');
    container.append(empty);
    return;
  }

  summary.textContent = t(
    repositories.length === 1 ? 'diagnostics.apt_count_one' : 'diagnostics.apt_count_other',
    { count: repositories.length }
  );

  if (!repositories.length) {
    const empty = document.createElement('div');
    empty.className = 'diag-empty';
    empty.textContent = t('diagnostics.apt_none');
    container.append(empty);
    return;
  }

  repositories.forEach(repository => {
    const card = document.createElement('article');
    card.className = 'diag-apt-row';

    const name = document.createElement('div');
    name.className = 'diag-apt-name';
    name.textContent = repository.name || t('diagnostics.apt_default_name');

    const uri = document.createElement('div');
    uri.className = 'diag-apt-uri';
    uri.textContent = repository.uri || '--';

    const details = document.createElement('div');
    details.className = 'diag-apt-meta';

    const fields = [
      [t('diagnostics.apt_suites'), repository.suites],
      [t('diagnostics.apt_components'), repository.components],
      [t('diagnostics.apt_architectures'), repository.architectures]
    ];

    fields.forEach(([label, values]) => {
      const detail = document.createElement('div');
      detail.textContent =
        `${label}: ${
          Array.isArray(values) && values.length
            ? values.join(', ')
            : t('diagnostics.apt_default_val')
        }`;

      details.append(detail);
    });

    const source = document.createElement('div');
    source.className = 'diag-apt-source';
    source.textContent = t('diagnostics.apt_config', { file: repository.file || '--' });

    card.append(name, uri, details, source);
    container.append(card);
  });
}

function renderWallclockServices(services) {
  const container = $('wallclock-services');

  if (!Array.isArray(services) || !services.length) {
    container.replaceChildren();
    const empty = document.createElement('div');
    empty.className = 'diag-empty';
    empty.textContent = t('diagnostics.services_unavailable');
    container.append(empty);
    setText('service-summary', t('diagnostics.services_no_data'));
    return;
  }

  const healthy = services.filter(s =>
    ['active', 'completed', 'scheduled', 'ready', 'activating'].includes(s.status)).length;

  setText('service-summary', t('diagnostics.services_healthy', { healthy, total: services.length }));

  container.replaceChildren(...services.map(service => {
    const card = document.createElement('div');
    card.className = 'diag-service';

    const name = document.createElement('span');
    name.className = 'diag-service-name';
    name.textContent = service.unit || t('diagnostics.service_default_name');

    const status = document.createElement('span');
    status.className = `diag-status ${statusClass(service.status)}`;
    status.textContent = statusLabel(service.status);

    card.append(name, status);
    return card;
  }));
}



async function updateDiagnostics() {
  try {
    const response = await fetch(`/data.json?t=${Date.now()}`, {
      cache: 'no-store'
    });

    if (!response.ok) throw new Error(`HTTP ${response.status}`);

    const data = await response.json();
    const network = data.network || {};

    $('network-dot').classList.toggle('offline', !network.online);
    $('network-label').textContent = t('header.network');
    $('network-label').title = i18n
      ? i18n.networkLabel(network)
      : (network.online ? 'ONLINE' : 'OFFLINE');

    const d = data.diagnostics;

    if (!d) throw new Error('Diagnostics data missing');

     renderHardware(d, { ...(data.system || {}), network });
     renderRebootStatus(d.reboot);
     renderAptRepositories(d.repositories);
     renderWallclockServices(d.services);
 
    const updated = data.updated_at;
    setText('updated-at', updated
      ? t('common.updated_at', { time: i18n ? i18n.formatTime(updated) : new Date(updated).toLocaleTimeString() })
      : t('common.data_updated'));
  } catch (error) {
    setText('updated-at', t('common.update_error'));
    $('network-label').textContent = t('header.network');
    $('network-label').title = t('common.data_unavailable');
    $('network-dot').classList.add('offline');
    setText('service-summary', t('common.unavailable'));
    console.error('WallClock diagnostics:', error);
  }
}

window.addEventListener('wallclock-language-changed', updateDiagnostics);
updateDiagnostics();
setInterval(updateDiagnostics, 5000);
