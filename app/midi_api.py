#!/usr/bin/env python3
"""API per la gestione della raccolta MIDI di WallClock."""

import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

import mido

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from audio.manager_client import send_command
from audio.audio import bluetooth_available, load_config
import i18n

MIDI_ROOT = PROJECT_DIR / "audio" / "media" / "midi"
MAX_UPLOAD_SIZE = 20 * 1024 * 1024
MAX_JSON_SIZE = 4096

def _reject_symlinks(relative):
    """Impedisce di attraversare collegamenti simbolici."""
    if not isinstance(relative, str) or "\\" in relative:
        raise ValueError(i18n.t("errors.path_invalid"))

    requested = Path(relative)

    if requested.is_absolute() or ".." in requested.parts:
        raise ValueError(i18n.t("errors.path_forbidden"))

    current = MIDI_ROOT

    for part in requested.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(i18n.t("errors.symlinks_forbidden"))


def resolve_folder(relative=""):
    """Risolve una cartella all'interno della raccolta MIDI."""
    _reject_symlinks(relative)

    root = MIDI_ROOT.resolve(strict=True)
    target = (root / relative).resolve(strict=True)

    if not target.is_relative_to(root):
        raise ValueError(i18n.t("errors.midi_outside_root"))

    if not target.is_dir():

        raise ValueError(i18n.t("errors.midi_folder_invalid"))

    return target


def resolve_file(relative):
    """Risolve un file MIDI all'interno della raccolta."""
    _reject_symlinks(relative)

    root = MIDI_ROOT.resolve(strict=True)
    target = (root / relative).resolve(strict=True)

    if not target.is_relative_to(root):
        raise ValueError(i18n.t("errors.midi_outside_root"))

    if not target.is_file():

        raise ValueError(i18n.t("errors.midi_file_invalid"))

    if target.suffix.lower() not in (".mid", ".midi"):
        raise ValueError(i18n.t("errors.midi_ext_only"))

    return target

def valid_name(name):
    """Controlla un nome singolo, senza componenti di percorso."""
    return (
        isinstance(name, str)
        and name not in ("", ".", "..")
        and "/" not in name
        and "\\" not in name
        and "\x00" not in name
        and len(name) <= 180
    )


def list_folder(relative=""):
    """Restituisce cartelle e file MIDI della cartella richiesta."""
    folder = resolve_folder(relative)
    entries = []

    for item in folder.iterdir():
        if item.is_symlink():
            continue

        if item.is_dir():
            entries.append({
                "name": item.name,
                "type": "folder",
                "path": (Path(relative) / item.name).as_posix(),
            })
        elif item.is_file() and item.suffix.lower() in (".mid", ".midi"):
            entries.append({
                "name": item.name,
                "type": "file",
                "path": (Path(relative) / item.name).as_posix(),
            })

    entries.sort(key=lambda item: (
        item["type"] != "folder",
        item["name"].casefold(),
    ))

    return {
        "ok": True,
        "folder": relative,
        "entries": entries,
    }

def create_folder(parent, name):
    """Crea una sottocartella nella raccolta MIDI."""
    if not valid_name(name):
        raise ValueError(i18n.t("errors.midi_folder_name_invalid"))

    folder = resolve_folder(parent)
    target = folder / name

    if target.exists() or target.is_symlink():
        raise FileExistsError(i18n.t("errors.midi_folder_exists"))

    target.mkdir()
    return {"ok": True, "name": name}


def delete_file(relative):
    """Elimina un singolo file MIDI."""
    _reject_symlinks(relative)
    target = resolve_file(relative)
    target.unlink()
    return {"ok": True}


def delete_folder(relative):
    """Elimina esclusivamente una cartella vuota."""
    if not isinstance(relative, str) or not relative:
        raise ValueError(i18n.t("errors.midi_root_delete"))

    _reject_symlinks(relative)
    target = resolve_folder(relative)
    target.rmdir()
    return {"ok": True}


def upload_file(folder_relative, filename, source, content_length):
    """Carica e verifica un file MIDI senza sovrascrivere file esistenti."""
    if not valid_name(filename):
        raise ValueError(i18n.t("errors.midi_file_name_invalid"))

    if Path(filename).suffix.lower() not in (".mid", ".midi"):
        raise ValueError(i18n.t("errors.midi_ext_only"))

    if not isinstance(content_length, int) or not 0 < content_length <= MAX_UPLOAD_SIZE:
        raise ValueError(i18n.t("errors.midi_file_size_invalid"))

    folder = resolve_folder(folder_relative)
    target = folder / filename

    if target.exists() or target.is_symlink():
        raise FileExistsError(i18n.t("errors.midi_file_exists"))

    temporary = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".midi-upload-",
            suffix=".tmp",
            dir=folder,
            delete=False,
        ) as output:
            temporary = Path(output.name)
            remaining = content_length

            while remaining:
                chunk = source.read(min(65536, remaining))
                if not chunk:
                    raise ValueError(i18n.t("errors.midi_upload_incomplete"))
                output.write(chunk)
                remaining -= len(chunk)

        # Verifica che il file sia un MIDI leggibile.
        midi = mido.MidiFile(str(temporary), clip=True)
        if not midi.tracks:
            raise ValueError(i18n.t("errors.midi_no_tracks"))

        # Creazione atomica: non sovrascrive un file concorrente.
        os.link(temporary, target)

        return {
            "ok": True,
            "name": filename,
            "size": content_length,
        }

    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)

def read_json(handler):
    """Legge una richiesta JSON con dimensione limitata."""
    length = int(handler.headers.get("Content-Length", "0"))

    if length <= 0 or length > MAX_JSON_SIZE:
        raise ValueError(i18n.t("errors.request_size_invalid"))

    payload = json.loads(handler.rfile.read(length))

    if not isinstance(payload, dict):
        raise ValueError(i18n.t("errors.json_invalid"))

    return payload


def breadcrumbs(relative):
    """Genera i segmenti del percorso corrente."""
    parts = Path(relative).parts
    result = [{"name": i18n.t("midi.breadcrumb_root"), "path": ""}]
    current = Path()

    for part in parts:
        current = current / part
        result.append({
            "name": part,
            "path": current.as_posix(),
        })

    return result


def manager_status():
    """Restituisce lo stato del gestore audio centrale."""
    return send_command("status")

def speaker_status():
    """Verifica la disponibilità dello speaker Bluetooth."""
    try:
        config = load_config()
        device = config.get("bluetooth_device")

        available = (
            isinstance(device, str)
            and bool(device.strip())
            and bluetooth_available(device)
        )

        return {"ok": True, "available": available}
    except Exception:
        return {"ok": True, "available": False}

def handle_get(handler, parsed):
    """Gestisce le richieste GET dell'API MIDI."""
    if parsed.path == "/api/midi/status":
        return manager_status()
    if parsed.path == "/api/midi/availability":
        return speaker_status()

    if parsed.path == "/api/midi":
        query = parse_qs(parsed.query, keep_blank_values=True)
        folder_values = query.get("folder", [""])

        if len(folder_values) != 1:
            raise ValueError(i18n.t("errors.midi_param_folder"))

        relative = folder_values[0]
        result = list_folder(relative)
        result["breadcrumbs"] = breadcrumbs(relative)
        return result

    return None

def handle_post(handler, parsed):
    """Gestisce le operazioni di modifica e riproduzione MIDI."""
    path = parsed.path

    if path == "/api/midi/folder":
        payload = read_json(handler)
        return create_folder(
            payload.get("folder", ""),
            payload.get("name", ""),
        )

    if path == "/api/midi/delete":
        payload = read_json(handler)
        return delete_file(payload.get("filename"))

    if path == "/api/midi/delete-folder":
        payload = read_json(handler)
        return delete_folder(payload.get("folder"))

    if path == "/api/midi/play":
        payload = read_json(handler)
        filename = payload.get("filename")
        resolve_file(filename)
        return send_command("play_midi", filename=filename)

    if path == "/api/midi/stop":
        read_json(handler)
        return send_command("stop")

    if path == "/api/midi/upload":
        query = parse_qs(parsed.query, keep_blank_values=True)
        folders = query.get("folder", [""])

        if len(folders) != 1:
            raise ValueError(i18n.t("errors.midi_param_folder"))

        filename = unquote(handler.headers.get("X-MIDI-Filename", ""))
        raw_length = handler.headers.get("Content-Length", "")

        try:
            content_length = int(raw_length)
        except (TypeError, ValueError):
            raise ValueError(i18n.t("errors.midi_size_header_invalid"))

        return upload_file(
            folders[0],
            filename,
            handler.rfile,
            content_length,
        )

    return None
