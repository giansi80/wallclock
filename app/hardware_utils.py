#!/usr/bin/env python3
"""Funzioni condivise per rilevare e risolvere hardware, rete e storage."""

import os
import subprocess
from pathlib import Path

BACKLIGHT_ROOT = Path("/sys/class/backlight")
NET_ROOT = Path("/sys/class/net")

# Prefissi di interfacce virtuali da escludere durante il rilevamento automatico
_VIRTUAL_NET_PREFIXES = (
    "lo",
    "docker",
    "br-",
    "veth",
    "virbr",
    "tailscale",
    "wg",
    "tun",
    "tap",
    "podman",
)


def resolve_backlight_path(configured_path="auto", require_bl_power=False):
    """Risolve il percorso sysfs del backlight del display.

    Se `configured_path` è vuoto o 'auto', seleziona automaticamente il primo
    dispositivo valido in /sys/class/backlight/. Se è impostato un percorso
    esplicito lo usa se valido, con fallback automatico se non esiste.
    """
    required_files = ("bl_power",) if require_bl_power else ("brightness", "max_brightness")

    def is_valid_device(candidate):
        return candidate.is_dir() and all((candidate / name).exists() for name in required_files)

    raw = str(configured_path or "").strip()
    if raw and raw.lower() != "auto":
        explicit = Path(raw)
        if is_valid_device(explicit):
            return explicit

    if BACKLIGHT_ROOT.is_dir():
        for entry in sorted(BACKLIGHT_ROOT.iterdir(), key=lambda p: p.name):
            if is_valid_device(entry):
                return entry

    return None


def _default_route_interface(ip_version):
    """Legge l'interfaccia della default route tramite `ip route`."""
    try:
        result = subprocess.run(
            ["ip", f"-{ip_version}", "route", "show", "default"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        if result.returncode != 0:
            return None
        for line in result.stdout.splitlines():
            fields = line.split()
            if "dev" in fields:
                idx = fields.index("dev")
                if idx + 1 < len(fields):
                    iface = fields[idx + 1]
                    if (NET_ROOT / iface).is_dir():
                        return iface
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def network_interface_type(interface):
    """Classifica il tipo di interfaccia ('wifi', 'ethernet' o 'network')."""
    if not interface:
        return "network"
    iface_dir = NET_ROOT / interface
    if (iface_dir / "wireless").is_dir() or interface.startswith(("wl", "wifi")):
        return "wifi"
    if interface.startswith(("eth", "en")):
        return "ethernet"
    return "network"


def resolve_network_interface(configured_interface="auto"):
    """Risolve l'interfaccia di rete da monitorare.

    Con valore esplicito (es. 'eth0', 'wlan0') lo mantiene invariato.
    Con 'auto' o vuoto sceglie l'interfaccia della default route attiva,
    oppure la migliore interfaccia fisica disponibile.
    """
    raw = str(configured_interface or "").strip()
    if raw and raw.lower() != "auto":
        return raw

    for version in (4, 6):
        iface = _default_route_interface(version)
        if iface:
            return iface

    candidates = []
    if NET_ROOT.is_dir():
        for entry in sorted(NET_ROOT.iterdir(), key=lambda p: p.name):
            name = entry.name
            if name == "lo" or name.startswith(_VIRTUAL_NET_PREFIXES):
                continue
            try:
                is_up = (entry / "operstate").read_text().strip() == "up"
            except OSError:
                is_up = False
            kind = network_interface_type(name)
            priority = (
                0 if is_up else 1,
                0 if kind == "ethernet" else (1 if kind == "wifi" else 2),
                name,
            )
            candidates.append((priority, name))

    if candidates:
        candidates.sort(key=lambda item: item[0])
        return candidates[0][1]

    return "eth0"


def resolve_storage_mounts(configured_mounts, project_root):
    """Restituisce l'elenco ordinato dei mountpoint da monitorare in Diagnostica.

    Se `configured_mounts` è una lista esplicita non vuota in settings.json,
    la usa in modo conservativo. Altrimenti monitora sempre `/` e aggiunge
    automaticamente `audio/media` e `archive-old` solo se risultano montati
    come partizioni autonome.
    """
    if isinstance(configured_mounts, list):
        cleaned = []
        for item in configured_mounts:
            if isinstance(item, str):
                path = item.strip()
                if path and path not in cleaned:
                    cleaned.append(path)
        if cleaned:
            return cleaned

    mounts = ["/"]
    root_path = Path(project_root)
    for rel in ("audio/media", "archive-old"):
        candidate = str(root_path / rel)
        try:
            if os.path.ismount(candidate) and candidate not in mounts:
                mounts.append(candidate)
        except OSError:
            pass
    return mounts
