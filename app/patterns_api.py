#!/usr/bin/env python3
"""API per la gestione e riproduzione dei pattern sonori personalizzati (.txt)."""

import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, unquote

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

from audio.audio import bluetooth_available, load_config
from audio.manager_client import send_command
from audio.pattern_parser import (
    MAX_FILE_BYTES,
    PatternParseError,
    parse_pattern_bytes,
    parse_pattern_file,
)

PATTERNS_ROOT = PROJECT_DIR / "audio" / "media" / "patterns"
MAX_JSON_SIZE = 131_072  # 128 KiB per supportare salvataggio contenuto .txt via editor


def valid_name(name):
    """Controlla un nome file singolo, senza componenti di percorso."""
    return (
        isinstance(name, str)
        and name not in ("", ".", "..")
        and "/" not in name
        and "\\" not in name
        and "\x00" not in name
        and len(name) <= 180
    )


def _reject_invalid_path(filename):
    """Impedisce percorsi relativi nidificati, assoluti o symlink."""
    if not valid_name(filename):
        raise ValueError("Nome file pattern non valido.")

    candidate = PATTERNS_ROOT / filename
    if candidate.is_symlink():
        raise ValueError("I collegamenti simbolici non sono consentiti.")


def resolve_file(filename):
    """Risolve un file .txt direttamente dentro la cartella patterns."""
    _reject_invalid_path(filename)

    root = PATTERNS_ROOT.resolve(strict=True)
    target = (root / filename).resolve(strict=True)

    if target.parent != root:
        raise ValueError("Percorso fuori dalla cartella patterns.")

    if not target.is_file():
        raise ValueError("File pattern non valido.")

    if target.suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")

    return target


def list_patterns():
    """Restituisce tutti i file .txt presenti in audio/media/patterns/."""
    root = PATTERNS_ROOT.resolve(strict=True)
    items = []

    for entry in root.iterdir():
        if entry.is_symlink() or not entry.is_file():
            continue

        if entry.suffix.lower() != ".txt":
            continue

        try:
            size = entry.stat().st_size
        except OSError:
            continue

        try:
            parsed = parse_pattern_file(entry)
            items.append({
                "filename": entry.name,
                "valid": True,
                "size": size,
                **parsed.to_summary(),
            })
        except (PatternParseError, OSError) as error:
            items.append({
                "filename": entry.name,
                "valid": False,
                "name": entry.stem,
                "description": "",
                "size": size,
                "error": str(error),
            })

    items.sort(key=lambda item: (
        not item["valid"],
        item["name"].casefold(),
        item["filename"].casefold(),
    ))

    return {
        "ok": True,
        "patterns": items,
    }


def get_pattern_content(filename):
    """Restituisce il contenuto testuale di un pattern .txt per l'editor."""
    target = resolve_file(filename)
    size = target.stat().st_size
    if size > MAX_FILE_BYTES:
        raise ValueError(
            f"Dimensione file non valida (massimo {MAX_FILE_BYTES // 1024} KiB)."
        )

    raw_bytes = target.read_bytes()
    try:
        content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise ValueError(f"Codifica UTF-8 non valida: {error.reason}.") from error

    try:
        parsed = parse_pattern_bytes(raw_bytes)
        return {
            "ok": True,
            "filename": target.name,
            "content": content,
            "valid": True,
            **parsed.to_summary(),
        }
    except PatternParseError as error:
        return {
            "ok": True,
            "filename": target.name,
            "content": content,
            "valid": False,
            "error": str(error),
        }


def validate_pattern_content(content):
    """Valida il testo dell'editor senza salvare su disco."""
    if not isinstance(content, str):
        raise ValueError("Contenuto pattern non valido.")

    parsed = parse_pattern_bytes(content.encode("utf-8"))
    return {
        "ok": True,
        "valid": True,
        **parsed.to_summary(),
    }


def save_pattern(filename, content, overwrite=False):
    """Valida e salva in modo atomico un pattern .txt dall'editor."""
    if not valid_name(filename):
        raise ValueError("Nome file non valido.")

    if Path(filename).suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")

    if not isinstance(content, str):
        raise ValueError("Contenuto pattern non valido.")

    if not isinstance(overwrite, bool):
        raise ValueError("Parametro 'overwrite' non valido.")

    data = content.encode("utf-8")
    if not data or len(data) > MAX_FILE_BYTES:
        raise ValueError(
            f"Dimensione file non valida (massimo {MAX_FILE_BYTES // 1024} KiB)."
        )

    parsed = parse_pattern_bytes(data)

    root = PATTERNS_ROOT.resolve(strict=True)
    target = root / filename

    if target.is_symlink():
        raise ValueError("I collegamenti simbolici non sono consentiti.")

    if target.exists() and not overwrite:
        raise FileExistsError("Esiste già un pattern con questo nome.")

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".pattern-save-",
            suffix=".tmp",
            dir=root,
            delete=False,
        ) as output:
            temporary = Path(output.name)
            output.write(data)

        if overwrite:
            os.replace(temporary, target)
            temporary = None
        else:
            os.link(temporary, target)

        return {
            "ok": True,
            "filename": filename,
            "size": len(data),
            **parsed.to_summary(),
        }
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def delete_pattern(filename):
    """Elimina un singolo file pattern .txt."""
    target = resolve_file(filename)
    target.unlink()
    return {"ok": True}


def upload_pattern(filename, source, content_length):
    """Carica e valida un file pattern .txt senza sovrascrivere file esistenti."""
    if not valid_name(filename):
        raise ValueError("Nome file non valido.")

    if Path(filename).suffix.lower() != ".txt":
        raise ValueError("Sono ammessi soltanto file .txt.")

    if not isinstance(content_length, int) or not 0 < content_length <= MAX_FILE_BYTES:
        raise ValueError(
            f"Dimensione file non valida (massimo {MAX_FILE_BYTES // 1024} KiB)."
        )

    root = PATTERNS_ROOT.resolve(strict=True)
    target = root / filename

    if target.exists() or target.is_symlink():
        raise FileExistsError("Esiste già un pattern con questo nome.")

    raw_bytes = bytearray()
    remaining = content_length

    while remaining:
        chunk = source.read(min(16384, remaining))
        if not chunk:
            raise ValueError("Caricamento incompleto.")
        raw_bytes.extend(chunk)
        remaining -= len(chunk)

    data = bytes(raw_bytes)
    parsed = parse_pattern_bytes(data)

    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            prefix=".pattern-upload-",
            suffix=".tmp",
            dir=root,
            delete=False,
        ) as output:
            temporary = Path(output.name)
            output.write(data)

        # Creazione atomica: non sovrascrive un file concorrente.
        os.link(temporary, target)

        return {
            "ok": True,
            "filename": filename,
            "size": content_length,
            **parsed.to_summary(),
        }
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def read_json(handler):
    """Legge una richiesta JSON con dimensione limitata."""
    try:
        length = int(handler.headers.get("Content-Length", "0"))
    except (TypeError, ValueError) as error:
        raise ValueError("Dimensione richiesta non valida.") from error

    if length <= 0 or length > MAX_JSON_SIZE:
        raise ValueError("Dimensione richiesta non valida.")

    payload = json.loads(handler.rfile.read(length))

    if not isinstance(payload, dict):
        raise ValueError("Formato JSON non valido.")

    return payload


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
    """Gestisce le richieste GET dell'API Patterns."""
    if parsed.path == "/api/patterns/status":
        return manager_status()

    if parsed.path == "/api/patterns/availability":
        return speaker_status()

    if parsed.path == "/api/patterns/content":
        query = parse_qs(parsed.query, keep_blank_values=True)
        values = query.get("filename", [])
        if len(values) != 1:
            raise ValueError("Parametro filename non valido.")
        return get_pattern_content(values[0])

    if parsed.path == "/api/patterns":
        return list_patterns()

    return None


def handle_post(handler, parsed):
    """Gestisce caricamento, modifica, eliminazione e riproduzione dei pattern."""
    path = parsed.path

    if path == "/api/patterns/validate":
        payload = read_json(handler)
        return validate_pattern_content(payload.get("content"))

    if path == "/api/patterns/save":
        payload = read_json(handler)
        return save_pattern(
            payload.get("filename"),
            payload.get("content"),
            overwrite=payload.get("overwrite", False),
        )

    if path == "/api/patterns/delete":
        payload = read_json(handler)
        return delete_pattern(payload.get("filename"))

    if path == "/api/patterns/play":
        payload = read_json(handler)
        filename = payload.get("filename")
        output = payload.get("output")
        loop = payload.get("loop", False)
        if not isinstance(loop, bool):
            raise ValueError("Parametro 'loop' non valido (atteso booleano).")
        resolve_file(filename)
        return send_command("play_pattern", filename=filename, output=output, loop=loop)

    if path == "/api/patterns/stop":
        read_json(handler)
        return send_command("stop")

    if path == "/api/patterns/upload":
        filename = unquote(handler.headers.get("X-Pattern-Filename", ""))
        raw_length = handler.headers.get("Content-Length", "")

        try:
            content_length = int(raw_length)
        except (TypeError, ValueError) as error:
            raise ValueError("Dimensione file non valida.") from error

        return upload_pattern(filename, handler.rfile, content_length)

    return None
