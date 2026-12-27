#!/usr/bin/env python3
"""Parser e validatore per i file di pattern sonori personalizzati (.txt)."""

from dataclasses import dataclass
from pathlib import Path
import re
import sys

# Limiti compatibili con il modulo buzzer passivo MH-FMD su GPIO18:
# la banda di resa ottimale dichiarata è 2000-5000 Hz, ma accettiamo da 200 Hz
# per consentire melodie musicali ("do re mi fa sol la si") e toni tipo 500 Hz.
MIN_FREQ_HZ = 200.0
MAX_FREQ_HZ = 5000.0
OPTIMAL_MIN_FREQ_HZ = 2000.0
OPTIMAL_MAX_FREQ_HZ = 5000.0

MIN_DURATION_MS = 10
MAX_DURATION_MS = 10_000
MIN_SWEEP_DURATION_MS = 50
MAX_TRILL_STEP_MS = 2_000
MIN_TRILL_COUNT = 2
MAX_TRILL_COUNT = 200
MAX_CHORD_NOTES = 4

MIN_REPEAT = 1
MAX_REPEAT = 100
MIN_BPM = 30
MAX_BPM = 300

MAX_FILE_BYTES = 65_536  # 64 KiB
MAX_INSTRUCTIONS = 1_000
MAX_TOTAL_DURATION_MS = 120_000  # 120 secondi per singolo passaggio
MAX_NAME_LENGTH = 80
MAX_DESCRIPTION_LENGTH = 240

MIN_OCTAVE = 1
MAX_OCTAVE = 8

ALLOWED_METADATA_KEYS = ("name", "description", "repeat", "bpm")
ALLOWED_FRACTIONS = {
    "1": 1.0,
    "1/2": 0.5,
    "1/4": 0.25,
    "1/8": 0.125,
    "1/16": 0.0625,
    "1/32": 0.03125,
}

NOTE_SEMITONES = {
    # Notazione inglese
    "c": 0,
    "d": 2,
    "e": 4,
    "f": 5,
    "g": 7,
    "a": 9,
    "b": 11,
    # Notazione italiana
    "do": 0,
    "re": 2,
    "mi": 4,
    "fa": 5,
    "sol": 7,
    "la": 9,
    "si": 11,
}

NOTE_REGEX = re.compile(
    r"^(do|re|mi|fa|sol|la|si|c|d|e|f|g|a|b)([#b]?)([1-8])$",
    re.IGNORECASE,
)
FREQ_REGEX = re.compile(r"^(\d+(?:\.\d{1,2})?)hz$", re.IGNORECASE)
DURATION_MS_REGEX = re.compile(r"^(\d+)ms$", re.IGNORECASE)
DURATION_FRAC_REGEX = re.compile(r"^(1(?:/(?:2|4|8|16|32))?)(\.?)$")


class PatternParseError(ValueError):
    """Errore di validazione di un file pattern personalizzato."""

    def __init__(self, message, line_number=None):
        self.line_number = line_number
        if line_number is not None:
            full_message = f"Riga {line_number}: {message}"
        else:
            full_message = message
        super().__init__(full_message)


@dataclass(frozen=True)
class PatternStep:
    """Singola istruzione di un pattern (tono, pausa, accordo o sweep)."""

    kind: str  # "tone" | "rest" | "chord" | "sweep"
    frequency: float  # Hz (0.0 per rest; frequenza primaria per chord/sweep)
    duration_ms: int
    token: str
    line_number: int
    frequencies: tuple = ()  # Frequenze complete per tone/chord/sweep


@dataclass(frozen=True)
class ParsedPattern:
    """Rappresentazione validata di un file pattern .txt."""

    name: str
    description: str
    steps: tuple
    total_duration_ms: int
    warnings: tuple
    repeat: int = 1
    bpm: int = None

    @property
    def tone_count(self):
        return sum(1 for step in self.steps if step.kind != "rest")

    @property
    def has_chords(self):
        return any(step.kind == "chord" for step in self.steps)

    @property
    def has_effects(self):
        return any(step.kind == "sweep" for step in self.steps)

    def to_summary(self):
        """Restituisce i metadati sintetici pronti per JSON/API."""
        return {
            "name": self.name,
            "description": self.description,
            "repeat": self.repeat,
            "bpm": self.bpm,
            "step_count": len(self.steps),
            "tone_count": self.tone_count,
            "has_chords": self.has_chords,
            "has_effects": self.has_effects,
            "total_duration_ms": self.total_duration_ms,
            "warnings": list(self.warnings),
        }


def _parse_duration(token, line_number, bpm=None):
    ms_match = DURATION_MS_REGEX.match(token)
    if ms_match:
        duration_ms = int(ms_match.group(1))
        if not (MIN_DURATION_MS <= duration_ms <= MAX_DURATION_MS):
            raise PatternParseError(
                f"durata fuori intervallo ({duration_ms}ms); "
                f"valori ammessi: {MIN_DURATION_MS}-{MAX_DURATION_MS} ms.",
                line_number,
            )
        return duration_ms

    frac_match = DURATION_FRAC_REGEX.match(token)
    if frac_match:
        if bpm is None:
            raise PatternParseError(
                f"per usare la durata musicale '{token}' dichiarare prima 'bpm = ...'.",
                line_number,
            )
        fraction_key, dot = frac_match.groups()
        fraction = ALLOWED_FRACTIONS[fraction_key]
        # 1 intero (4/4) = 4 battute = 4 * (60000 / bpm) ms.
        duration_ms = round((60_000.0 / bpm) * 4.0 * fraction * (1.5 if dot else 1.0))
        if not (MIN_DURATION_MS <= duration_ms <= MAX_DURATION_MS):
            raise PatternParseError(
                f"durata musicale '{token}' a {bpm} BPM equivale a {duration_ms} ms; "
                f"valori ammessi: {MIN_DURATION_MS}-{MAX_DURATION_MS} ms.",
                line_number,
            )
        return duration_ms

    raise PatternParseError(
        f"durata non valida '{token}' "
        "(atteso formato es. 200ms oppure, con bpm, 1/4, 1/8, 1/2, 1, 1/4.).",
        line_number,
    )


def _validate_frequency(frequency, token, line_number):
    if not (MIN_FREQ_HZ <= frequency <= MAX_FREQ_HZ):
        raise PatternParseError(
            f"frequenza fuori intervallo per '{token}' ({frequency:g} Hz); "
            f"valori ammessi: {MIN_FREQ_HZ:g}-{MAX_FREQ_HZ:g} Hz.",
            line_number,
        )
    return round(frequency, 2)


def _parse_note_frequency(token, line_number):
    match = NOTE_REGEX.match(token)
    if not match:
        return None

    note_name, accidental, octave_text = match.groups()
    octave = int(octave_text)
    if not (MIN_OCTAVE <= octave <= MAX_OCTAVE):
        raise PatternParseError(
            f"ottava non valida in '{token}' (ammessa: {MIN_OCTAVE}-{MAX_OCTAVE}).",
            line_number,
        )

    semitone = NOTE_SEMITONES[note_name.lower()]
    if accidental == "#":
        semitone += 1
    elif accidental == "b":
        semitone -= 1

    # Riferimento temperamento equabile: A4 / La4 = 440 Hz (nota MIDI 69).
    midi_note = (octave + 1) * 12 + semitone
    frequency = 440.0 * (2.0 ** ((midi_note - 69) / 12.0))
    return _validate_frequency(frequency, token, line_number)


def _parse_pitch(token, line_number):
    """Analizza una singola nota musicale o frequenza Hz."""
    freq_match = FREQ_REGEX.match(token)
    if freq_match:
        frequency = float(freq_match.group(1))
        if frequency == 0:
            raise PatternParseError(
                "0Hz non è ammesso; usare REST per le pause.",
                line_number,
            )
        return _validate_frequency(frequency, token, line_number)

    note_frequency = _parse_note_frequency(token, line_number)
    if note_frequency is not None:
        return note_frequency

    raise PatternParseError(
        f"nota o frequenza non riconosciuta: '{token}'.",
        line_number,
    )


def _parse_instruction(stripped, line_number, bpm=None):
    """Restituisce una lista di PatternStep generati da una riga."""
    parts = stripped.split()
    keyword = parts[0].lower()

    if keyword == "sweep":
        if len(parts) != 4:
            raise PatternParseError(
                "formato SWEEP non valido "
                "(atteso 'SWEEP <inizio> <fine> <durata>').",
                line_number,
            )
        start_freq = _parse_pitch(parts[1], line_number)
        end_freq = _parse_pitch(parts[2], line_number)
        duration_ms = _parse_duration(parts[3], line_number, bpm=bpm)
        if duration_ms < MIN_SWEEP_DURATION_MS:
            raise PatternParseError(
                f"durata SWEEP troppo breve ({duration_ms}ms); "
                f"minimo {MIN_SWEEP_DURATION_MS} ms.",
                line_number,
            )
        return [
            PatternStep(
                kind="sweep",
                frequency=start_freq,
                duration_ms=duration_ms,
                token=stripped,
                line_number=line_number,
                frequencies=(start_freq, end_freq),
            )
        ]

    if keyword == "trill":
        if len(parts) != 5:
            raise PatternParseError(
                "formato TRILL non valido "
                "(atteso 'TRILL <nota1> <nota2> <durata_passo> <ripetizioni>').",
                line_number,
            )
        freq1 = _parse_pitch(parts[1], line_number)
        freq2 = _parse_pitch(parts[2], line_number)
        step_ms = _parse_duration(parts[3], line_number, bpm=bpm)
        if step_ms > MAX_TRILL_STEP_MS:
            raise PatternParseError(
                f"durata passo TRILL eccessiva ({step_ms}ms); "
                f"massimo {MAX_TRILL_STEP_MS} ms.",
                line_number,
            )
        if not parts[4].isdigit():
            raise PatternParseError(
                f"numero ripetizioni TRILL non valido '{parts[4]}' "
                f"(atteso intero {MIN_TRILL_COUNT}-{MAX_TRILL_COUNT}).",
                line_number,
            )
        count = int(parts[4])
        if not (MIN_TRILL_COUNT <= count <= MAX_TRILL_COUNT):
            raise PatternParseError(
                f"ripetizioni TRILL fuori intervallo ({count}); "
                f"valori ammessi: {MIN_TRILL_COUNT}-{MAX_TRILL_COUNT}.",
                line_number,
            )
        result = []
        for index in range(count):
            freq = freq1 if index % 2 == 0 else freq2
            tok = parts[1] if index % 2 == 0 else parts[2]
            result.append(
                PatternStep(
                    kind="tone",
                    frequency=freq,
                    duration_ms=step_ms,
                    token=tok,
                    line_number=line_number,
                    frequencies=(freq,),
                )
            )
        return result

    if len(parts) != 2:
        raise PatternParseError(
            "formato istruzione non valido "
            "(atteso '<nota|frequenzaHz|accordo|REST> <durata>', "
            "'SWEEP ...' o 'TRILL ...'; i commenti devono iniziare con '#').",
            line_number,
        )

    first, second = parts
    duration_ms = _parse_duration(second, line_number, bpm=bpm)

    if first.lower() == "rest":
        return [
            PatternStep(
                kind="rest",
                frequency=0.0,
                duration_ms=duration_ms,
                token="REST",
                line_number=line_number,
                frequencies=(),
            )
        ]

    if "+" in first:
        note_tokens = first.split("+")
        if any(not tok for tok in note_tokens):
            raise PatternParseError(
                f"accordo non valido '{first}' (nessuno spazio o '+' vuoto).",
                line_number,
            )
        if len(note_tokens) < 2 or len(note_tokens) > MAX_CHORD_NOTES:
            raise PatternParseError(
                f"un accordo deve avere tra 2 e {MAX_CHORD_NOTES} note ({first}).",
                line_number,
            )
        freqs = []
        for tok in note_tokens:
            freq = _parse_pitch(tok, line_number)
            if freq not in freqs:
                freqs.append(freq)
        if len(freqs) == 1:
            return [
                PatternStep(
                    kind="tone",
                    frequency=freqs[0],
                    duration_ms=duration_ms,
                    token=first,
                    line_number=line_number,
                    frequencies=(freqs[0],),
                )
            ]
        return [
            PatternStep(
                kind="chord",
                frequency=freqs[0],
                duration_ms=duration_ms,
                token=first,
                line_number=line_number,
                frequencies=tuple(freqs),
            )
        ]

    frequency = _parse_pitch(first, line_number)
    return [
        PatternStep(
            kind="tone",
            frequency=frequency,
            duration_ms=duration_ms,
            token=first,
            line_number=line_number,
            frequencies=(frequency,),
        )
    ]


def _parse_metadata_line(stripped, line_number, metadata):
    key_raw, value_raw = stripped.split("=", 1)
    key = key_raw.strip().lower()
    value = value_raw.strip()

    if key not in ALLOWED_METADATA_KEYS:
        raise PatternParseError(
            f"chiave metadato non riconosciuta '{key}' "
            f"(chiavi ammesse: {', '.join(ALLOWED_METADATA_KEYS)}).",
            line_number,
        )

    if key in metadata:
        raise PatternParseError(
            f"metadato '{key}' duplicato.",
            line_number,
        )

    if key == "name":
        if not value:
            raise PatternParseError(
                "il metadato 'name' non può essere vuoto.",
                line_number,
            )
        if len(value) > MAX_NAME_LENGTH:
            raise PatternParseError(
                f"il metadato 'name' supera il limite di {MAX_NAME_LENGTH} caratteri.",
                line_number,
            )
        metadata[key] = value
    elif key == "description":
        if len(value) > MAX_DESCRIPTION_LENGTH:
            raise PatternParseError(
                "il metadato 'description' supera il limite di "
                f"{MAX_DESCRIPTION_LENGTH} caratteri.",
                line_number,
            )
        metadata[key] = value
    elif key == "repeat":
        if not value.isdigit():
            raise PatternParseError(
                f"valore 'repeat' non valido '{value}' "
                f"(atteso intero {MIN_REPEAT}-{MAX_REPEAT}).",
                line_number,
            )
        repeat_value = int(value)
        if not (MIN_REPEAT <= repeat_value <= MAX_REPEAT):
            raise PatternParseError(
                f"valore 'repeat' fuori intervallo ({repeat_value}); "
                f"valori ammessi: {MIN_REPEAT}-{MAX_REPEAT}.",
                line_number,
            )
        metadata[key] = repeat_value
    elif key == "bpm":
        if not value.isdigit():
            raise PatternParseError(
                f"valore 'bpm' non valido '{value}' "
                f"(atteso intero {MIN_BPM}-{MAX_BPM}).",
                line_number,
            )
        bpm_value = int(value)
        if not (MIN_BPM <= bpm_value <= MAX_BPM):
            raise PatternParseError(
                f"valore 'bpm' fuori intervallo ({bpm_value}); "
                f"valori ammessi: {MIN_BPM}-{MAX_BPM}.",
                line_number,
            )
        metadata[key] = bpm_value


def parse_pattern_text(text):
    """Analizza e valida il contenuto testuale di un pattern .txt."""
    if not isinstance(text, str):
        raise PatternParseError("Il contenuto del pattern deve essere testuale.")

    if "\x00" in text:
        raise PatternParseError("Il file contiene caratteri binari non ammessi.")

    encoded_size = len(text.encode("utf-8"))
    if encoded_size > MAX_FILE_BYTES:
        raise PatternParseError(
            f"Il file supera la dimensione massima di {MAX_FILE_BYTES} byte."
        )

    metadata = {}
    steps = []
    total_duration_ms = 0

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.strip()

        if not stripped or stripped.startswith("#"):
            continue

        if "=" in stripped:
            if steps:
                raise PatternParseError(
                    "i metadati devono essere dichiarati prima della prima istruzione sonora.",
                    line_number,
                )
            _parse_metadata_line(stripped, line_number, metadata)
            continue

        new_steps = _parse_instruction(
            stripped,
            line_number,
            bpm=metadata.get("bpm"),
        )
        for step in new_steps:
            steps.append(step)

            if len(steps) > MAX_INSTRUCTIONS:
                raise PatternParseError(
                    f"superato il numero massimo di {MAX_INSTRUCTIONS} istruzioni.",
                    line_number,
                )

            total_duration_ms += step.duration_ms
            if total_duration_ms > MAX_TOTAL_DURATION_MS:
                raise PatternParseError(
                    "superata la durata totale massima di "
                    f"{MAX_TOTAL_DURATION_MS // 1000} secondi.",
                    line_number,
                )

    if "name" not in metadata:
        raise PatternParseError(
            "Metadato obbligatorio mancante: inserire 'name = ...' prima delle istruzioni."
        )

    tone_steps = [step for step in steps if step.kind != "rest"]
    if not tone_steps:
        raise PatternParseError(
            "Il pattern deve contenere almeno un'istruzione sonora (nota o frequenza)."
        )

    warnings = []
    all_freqs = []
    for step in tone_steps:
        if step.frequencies:
            all_freqs.extend(step.frequencies)
        else:
            all_freqs.append(step.frequency)

    low_count = sum(
        1 for step in tone_steps
        if min(step.frequencies or (step.frequency,)) < OPTIMAL_MIN_FREQ_HZ
    )
    if low_count:
        min_freq = min(all_freqs)
        warnings.append(
            f"{low_count} istruzioni sotto {int(OPTIMAL_MIN_FREQ_HZ)} Hz "
            f"(minima: {min_freq:g} Hz). Il buzzer passivo MH-FMD rende al meglio "
            f"tra {int(OPTIMAL_MIN_FREQ_HZ)} e {int(OPTIMAL_MAX_FREQ_HZ)} Hz."
        )

    if any(step.kind == "chord" for step in tone_steps):
        warnings.append(
            "Contiene accordi: su Bluetooth vengono suonati in polifonia, "
            "sul buzzer monofonico vengono resi con arpeggio rapido."
        )

    return ParsedPattern(
        name=metadata["name"],
        description=metadata.get("description", ""),
        steps=tuple(steps),
        total_duration_ms=total_duration_ms,
        warnings=tuple(warnings),
        repeat=metadata.get("repeat", 1),
        bpm=metadata.get("bpm"),
    )


def parse_pattern_bytes(raw_bytes):
    """Decodifica e valida i byte grezzi di un file pattern .txt."""
    if not isinstance(raw_bytes, (bytes, bytearray)):
        raise PatternParseError("Contenuto binario non valido.")

    if len(raw_bytes) > MAX_FILE_BYTES:
        raise PatternParseError(
            f"Il file supera la dimensione massima di {MAX_FILE_BYTES} byte."
        )

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise PatternParseError(
            f"Codifica UTF-8 non valida: {error.reason}."
        ) from error

    return parse_pattern_text(text)


def parse_pattern_file(path):
    """Legge e valida un file pattern .txt dal filesystem."""
    file_path = Path(path)

    if file_path.suffix.lower() != ".txt":
        raise PatternParseError("Sono ammessi soltanto file con estensione .txt.")

    if not file_path.is_file():
        raise FileNotFoundError(f"File pattern non trovato: {file_path.name}")

    size = file_path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise PatternParseError(
            f"Il file supera la dimensione massima di {MAX_FILE_BYTES} byte."
        )

    return parse_pattern_bytes(file_path.read_bytes())


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Uso: pattern_parser.py file_pattern.txt")

    try:
        parsed = parse_pattern_file(sys.argv[1])
    except (OSError, PatternParseError) as error:
        print(f"ERRORE: {error}", file=sys.stderr)
        raise SystemExit(1) from error

    print(f"OK: {parsed.name}")
    if parsed.description:
        print(f"Descrizione: {parsed.description}")
    extras = []
    if parsed.bpm:
        extras.append(f"BPM: {parsed.bpm}")
    if parsed.repeat > 1:
        extras.append(f"Ripetizioni: {parsed.repeat}")
    if parsed.has_chords:
        extras.append("Accordi: sì")
    if parsed.has_effects:
        extras.append("Effetti SWEEP: sì")
    extra_text = f", {', '.join(extras)}" if extras else ""
    print(
        f"Istruzioni: {len(parsed.steps)} "
        f"({parsed.tone_count} toni, durata: {parsed.total_duration_ms} ms{extra_text})"
    )
    for warning in parsed.warnings:
        print(f"AVVISO: {warning}")


if __name__ == "__main__":
    main()
