'use strict';

const $ = id => document.getElementById(id);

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
  const labels = {
    active: 'ATTIVO',
    completed: 'COMPLETATO',
    scheduled: 'PROGRAMMATO',
    activating: 'IN AVVIO',
    ready: 'PRONTO',
    up: 'ONLINE',
    down: 'OFFLINE',
    failed: 'ERRORE',
    inactive: 'INATTIVO',
    running: 'IN ESECUZIONE',
    success: 'OK'
  };
  return labels[status] || status || 'SCONOSCIUTO';
}

function renderHardware(d, system) {
  const h = d.hardware || {};
  const s = d.software || {};
  const disks = Array.isArray(d.storage) ? d.storage : [];
  const n = d.network || {};

  setText('hardware-model', h.model);
  setText('hardware-host', `Hostname: ${h.hostname || '--'}`);
  setText('hardware-arch', `Architettura: ${h.architecture || '--'}`);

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
      ? `${usedMemory} MB usati · ${availableMemory} MB liberi / ${totalMemory} MB`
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
    currentElement.textContent = 'Stato non disponibile';
    currentElement.className = 'diag-detail neutral';
    historyElement.textContent = 'Storico non disponibile';
    historyElement.className = 'diag-detail';
  } else {
    const labels = {
      undervoltage: 'Sottotensione',
      frequency_capped: 'Frequenza limitata',
      throttled: 'CPU limitata',
      soft_temperature_limit: 'Limite termico'
    };

    const active = Object.entries(throttling.current || {})
      .filter(([, value]) => value)
      .map(([key]) => labels[key] || key);

    const historical = Object.entries(throttling.historical || {})
      .filter(([, value]) => value)
      .map(([key]) => labels[key] || key);

    currentElement.textContent = active.length
      ? `ANOMALIE ATTIVE: ${active.join(', ')}`
      : 'OK · Nessuna anomalia attiva';
    currentElement.className = `diag-detail ${active.length ? 'bad' : 'good'}`;

    historyElement.textContent = historical.length
      ? `Storico: ${historical.join(', ')}`
      : 'Storico: nessuna anomalia registrata';
    historyElement.className = `diag-detail ${historical.length ? 'neutral' : 'good'}`;
  }

  setText('software-os', s.os);
  setText('software-kernel', `Kernel: ${s.kernel || '--'}`);
  setText('software-python', `Python: ${s.python || '--'}`);
  setText('software-uptime', `Uptime: ${s.uptime_human || '--'}`);

  const rootDisk = disks.find(disk => disk.mountpoint === '/');
  const usedPercent = Number(rootDisk?.used_percent);

  setText('storage-used',
    rootDisk?.mounted && Number.isFinite(usedPercent)
      ? `${usedPercent.toFixed(1)}% utilizzato`
      : '--');

  setText('storage-detail',
    rootDisk?.mounted
      ? `${formatBytes(rootDisk.used_bytes)} usati · ${formatBytes(rootDisk.free_bytes)} liberi / ${formatBytes(rootDisk.total_bytes)}`
      : 'Filesystem non disponibile');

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
        ? `${formatBytes(disk.used_bytes)} usati · ${formatBytes(disk.free_bytes)} liberi / ${formatBytes(disk.total_bytes)}`
        : 'Non montato o non disponibile';

      row.append(name, detail);
      storageList.appendChild(row);
    });
  }

  setText('network-interface', `Interfaccia: ${n.interface || '--'}`);
  setText('network-speed',
    `Velocità: ${n.speed_mbps ? `${n.speed_mbps} Mbps` : '--'}`);
  setText('network-mac', `MAC: ${n.mac || '--'}`);

  const gw4 = n.gateway_ipv4?.address || '--';
  const gw6 = n.gateway_ipv6?.address || '--';
  const gateways = [gw4, gw6].filter(value => value !== '--');
  setText('network-gateway',
    `Gateway: ${gateways.length ? gateways.join(' · ') : '--'}`);

  const network = system?.network || {};
  const ipv4 = Array.isArray(network.ipv4) ? network.ipv4 : [];
  const ipv6 = Array.isArray(network.ipv6) ? network.ipv6 : [];

  setText('network-ipv4',
    `IPv4: ${ipv4.length ? ipv4.join(', ') : '--'}`);
  setText('network-ipv6',
    `IPv6: ${ipv6.length ? ipv6.join(', ') : '--'}`);
}

function renderRebootStatus(reboot) {
  const statusElement = $('software-reboot');
  const packagesElement = $('software-reboot-packages');

  if (!reboot || typeof reboot.required !== 'boolean') {
    statusElement.textContent = 'Riavvio richiesto: dato non disponibile';
    packagesElement.hidden = true;
    packagesElement.textContent = '';
    return;
  }

  statusElement.textContent =
    `Riavvio richiesto: ${reboot.required ? 'Sì' : 'No'}`;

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
    ? `Pacchetti interessati: ${packages.join(', ')}`
    : 'Pacchetti interessati: non specificati';

  packagesElement.hidden = false;
}

function renderAptRepositories(repositories) {
  const container = $('apt-repositories');
  const summary = $('apt-repository-summary');

  container.replaceChildren();

  if (!Array.isArray(repositories)) {
    summary.textContent = 'Dati non disponibili';

    const empty = document.createElement('div');
    empty.className = 'diag-empty';
    empty.textContent = 'Repository non disponibili';
    container.append(empty);
    return;
  }

  summary.textContent =
    `${repositories.length} repository`;

  if (!repositories.length) {
    const empty = document.createElement('div');
    empty.className = 'diag-empty';
    empty.textContent = 'Nessun repository attivo rilevato';
    container.append(empty);
    return;
  }

  repositories.forEach(repository => {
    const card = document.createElement('article');
    card.className = 'diag-apt-row';

    const name = document.createElement('div');
    name.className = 'diag-apt-name';
    name.textContent = repository.name || 'Repository';

    const uri = document.createElement('div');
    uri.className = 'diag-apt-uri';
    uri.textContent = repository.uri || '--';

    const details = document.createElement('div');
    details.className = 'diag-apt-meta';

    const fields = [
      ['Distribuzione', repository.suites],
      ['Componenti', repository.components],
      ['Architetture', repository.architectures]
    ];

    fields.forEach(([label, values]) => {
      const detail = document.createElement('div');
      detail.textContent =
        `${label}: ${
          Array.isArray(values) && values.length
            ? values.join(', ')
            : 'Predefinite'
        }`;

      details.append(detail);
    });

    const source = document.createElement('div');
    source.className = 'diag-apt-source';
    source.textContent = `Configurazione: ${repository.file || '--'}`;

    card.append(name, uri, details, source);
    container.append(card);
  });
}

function renderWallclockServices(services) {
  const container = $('wallclock-services');

  if (!Array.isArray(services) || !services.length) {
    container.innerHTML = '<div class="diag-empty">Dati servizi non disponibili</div>';
    setText('service-summary', 'Nessun dato');
    return;
  }

  const healthy = services.filter(s =>
    ['active', 'completed', 'scheduled', 'ready', 'activating'].includes(s.status)).length;

  setText('service-summary', `${healthy}/${services.length} regolari`);

  container.replaceChildren(...services.map(service => {
    const card = document.createElement('div');
    card.className = 'diag-service';

    const name = document.createElement('span');
    name.className = 'diag-service-name';
    name.textContent = service.unit || 'Servizio';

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
    const netOnlineLabel = network.type === 'wifi'
      ? 'WI-FI ONLINE'
      : (network.type === 'network' ? 'RETE ONLINE' : 'ETHERNET ONLINE');
    $('network-label').textContent = network.online
      ? netOnlineLabel
      : 'RETE ASSENTE';

    const d = data.diagnostics;

    if (!d) throw new Error('Dati diagnostici assenti');

     renderHardware(d, { ...(data.system || {}), network });
     renderRebootStatus(d.reboot);
     renderAptRepositories(d.repositories);
     renderWallclockServices(d.services);
 
    const updated = data.updated_at;
    setText('updated-at', updated
      ? `Aggiornato alle ${new Date(updated).toLocaleTimeString('it-IT')}`
      : 'Dati aggiornati');
  } catch (error) {
    setText('updated-at', 'Errore aggiornamento');
    $('network-label').textContent = 'DATI NON DISPONIBILI';
    $('network-dot').classList.add('offline');
    setText('service-summary', 'Dati non disponibili');
    console.error('WallClock diagnostics:', error);
  }
}

updateDiagnostics();
setInterval(updateDiagnostics, 5000);
