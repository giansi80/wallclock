# Sound Pattern Language Guide (`.txt`)

> **Language / Lingua:** **English** · [Italiano (PATTERNS.it.md)](PATTERNS.it.md)

WallClock includes a lightweight plain-text declarative language (`.txt`) designed to **compose, experiment with, and share** hourly chimes, jingles, chiptune melodies and custom alarms playable on both the **GPIO18 PWM passive buzzer** and a **Bluetooth A2DP speaker**.

Every rule in this guide matches the exact grammar implemented in the validator [audio/pattern_parser.py](../audio/pattern_parser.py) and the playback engine [audio/pattern_player.py](../audio/pattern_player.py).

---

## 1. Storage location and general file rules

- **Directory:** `audio/media/patterns/` (flat directory, no subfolders).
- **Extension:** `.txt` only.
- **Encoding:** plain **UTF-8** text (BOM and both Windows `\r\n` and Linux `\n` line endings are supported; binary bytes are rejected).
- **Maximum size:** `64 KiB` (`65,536` bytes).
- **Blank lines:** freely ignored (useful to separate bars or sections).
- **Comments:** any line starting with `#` (even after leading spaces) is ignored.
  - **Note:** inline end-of-line comments are not allowed (e.g. `C5 1/4 # note` raises an error; put the comment on the line above).
- **Case sensitivity:** metadata keys, note names, units (`Hz`, `ms`) and keywords (`REST`, `SWEEP`, `TRILL`) are **case-insensitive** (`C5`, `c5`, `Do5`, `DO5` are all equivalent).

---

## 2. Pattern file structure

Each file consists of **two ordered blocks**:

```text
# 1. METADATA block (must appear before the first sound instruction)
name = Pattern Name
description = Optional description
bpm = 120
repeat = 1

# 2. SOUND INSTRUCTIONS block (one instruction per line)
<instruction 1>
<instruction 2>
...
```

> **Ordering rule:** all `key = value` lines must appear **before** the first note, rest or effect. Declaring metadata after a sound instruction (or duplicating a key) triggers a validation error.

---

## 3. Available metadata keys

| Key | Required | Type / Range | Default | Description |
|---|---|---|---|---|
| `name` | **Yes** | Text, `1–80` chars | — | Display name shown on the Patterns page and sound selectors |
| `description` | No | Text, `0–240` chars | *(empty)* | Short description shown below the pattern title |
| `bpm` | No | Integer `30–300` | *(unset)* | Tempo in beats per minute; **required** to use musical fractional durations (`1/4`, `1/8`, etc.) |
| `repeat` | No | Integer `1–100` | `1` | Number of consecutive repetitions during manual playback from the Patterns page |

> **Note on `repeat` for automatic events:** when a pattern is assigned to **Hourly chime**, **PENDING alarm** or **DOWN alarm** in *Advanced Settings*, WallClock runs the player with `--once` and **ignores `repeat`** (playing the pattern exactly once; for `DOWN`, the event daemon repeats it every 30 s).

---

## 4. Expressing pitch (`<pitch>`)

Anywhere an instruction expects a pitch (`<pitch>`), you can use **two interchangeable formats** (even within the same file or the same chord):

### A. Explicit frequency in Hertz (`<n>Hz`)
- Format: integer or decimal number (up to 2 decimal places) followed by `Hz` **with no space**.
- Valid examples: `440Hz`, `2000Hz`, `2637.02Hz`, `3500hz`.
- Allowed range: **`200–5000 Hz`**.
- `0Hz` is not allowed: always use `REST` for silence.

### B. Musical note (English or Italian notation)
- Format: `<note>[# | b]<octave>` **with no space**.
- **Supported names:**
  - English: `C`, `D`, `E`, `F`, `G`, `A`, `B`
  - Italian: `Do`, `Re`, `Mi`, `Fa`, `Sol`, `La`, `Si`
- **Optional accidentals:** `#` (sharp, +1 semitone) or `b` (flat, −1 semitone).
- **Octave:** integer `1` to `8`, as long as the resulting frequency falls within the hardware range **`200–5000 Hz`** (roughly `G#3` ≈ `207.65 Hz` up to `D#8` ≈ `4978.03 Hz`).
- **Tuning:** standard 12-TET with `A4` / `La4 = 440 Hz` (MIDI note `69`).

#### Quick note ↔ frequency reference for WallClock

| Note (EN / IT) | Frequency (Hz) | Response on MH-FMD buzzer |
|---|---|---|
| `C4` / `Do4` | `261.63 Hz` | Audible (below optimal band) |
| `A4` / `La4` | `440.00 Hz` | Audible (below optimal band) |
| `C5` / `Do5` | `523.25 Hz` | Good for melodies |
| `C6` / `Do6` | `1046.50 Hz` | Clear and bright |
| `C7` / `Do7` | `2093.00 Hz` | **Optimal** (`2000–5000 Hz`) |
| `E7` / `Mi7` | `2637.02 Hz` | **Optimal** (`2000–5000 Hz`) |
| `A7` / `La7` | `3520.00 Hz` | **Optimal** (`2000–5000 Hz`) |
| `C8` / `Do8` | `4186.01 Hz` | **Optimal** (`2000–5000 Hz`) |

---

## 5. Expressing duration (`<duration>`)

Every instruction requires a duration in **milliseconds** or (when `bpm` is declared in metadata) in **musical fractions**. Both formats can be mixed in the same file.

### A. Milliseconds (`<n>ms`)
- Always available, even without `bpm`.
- Allowed range: **`10–10000 ms`** (10 ms to 10 s).
- Examples: `30ms`, `120ms`, `500ms`, `1500ms`.

### B. Musical fractions (require `bpm = ...`)
- Allowed values: `1` (whole note / 4 beats), `1/2` (half), `1/4` (quarter = 1 beat), `1/8` (eighth), `1/16` (sixteenth), `1/32` (thirty-second).
- **Optional dot `.`** after the fraction (e.g. `1/4.`, `1/8.`): extends duration by **50%** (`× 1.5`).
- Parser formula:
  `duration_ms = round((60000 / bpm) × 4 × fraction × (1.5 if dotted))`
- The computed duration must still fall within **`10–10000 ms`**.

#### Conversion example at `bpm = 120`

| Symbol | Note value | Duration at 120 BPM | Dotted (`.`) |
|---|---|---|---|
| `1` | Whole (4/4) | `2000 ms` | `3000 ms` |
| `1/2` | Half | `1000 ms` | `1500 ms` |
| `1/4` | Quarter (1 beat) | `500 ms` | `750 ms` |
| `1/8` | Eighth | `250 ms` | `375 ms` |
| `1/16` | Sixteenth | `125 ms` | `188 ms` |
| `1/32` | Thirty-second | `62 ms` | `94 ms` |

---

## 6. The 5 language instructions

Each line in the instructions block must match **one** of the following forms (space-separated tokens):

### 1. Single tone
```text
<pitch> <duration>
```
Plays a single note or frequency for the given duration.

```text
2000Hz 40ms
A4 1/4
F#5 1/8.
```

### 2. Rest (`REST`)
```text
REST <duration>
```
Inserts silence (turns off PWM on the buzzer; writes zero samples on Bluetooth).

```text
REST 120ms
REST 1/8
```

### 3. Chord (`+`)
```text
<pitch1>+<pitch2>[+<pitch3>[+<pitch4>]] <duration>
```
Combines **2 to 4** notes or frequencies joined by `+` (**no spaces** around `+`). Duplicates are removed automatically.

```text
C5+E5+G5 1/2
Do5+Mi5+Sol5+Si5 600ms
2000Hz+2500Hz 150ms
```

**Bluetooth vs Buzzer:**
- **Bluetooth speaker:** true **polyphony** (sine waves summed and normalized to prevent clipping).
- **GPIO18 PWM buzzer:** monophonic hardware rendered via a fast **chiptune-style arpeggio** cycling notes every `30 ms`.

### 4. Continuous glide (`SWEEP`)
```text
SWEEP <start_pitch> <end_pitch> <duration>
```
Smoothly glides from the start frequency to the end frequency (ascending or descending).
- Minimum duration: **`50 ms`** (maximum `10000 ms`).

```text
SWEEP 1000Hz 3000Hz 300ms
SWEEP C6 G5 1/2
```

**Bluetooth vs Buzzer:**
- **Bluetooth speaker:** continuous chirp with smooth phase accumulation.
- **GPIO18 PWM buzzer:** stepped PWM frequency glide every `15 ms`.

### 5. Alternating trill (`TRILL`)
```text
TRILL <pitch1> <pitch2> <step_duration> <repetitions>
```
Rapidly alternates two pitches (`pitch1`, `pitch2`, `pitch1`, ...) for the given number of steps.
- `<step_duration>`: duration of each individual step (`ms` or musical fraction; **max `2000 ms`**).
- `<repetitions>`: integer from **`2` to `200`** (total notes generated, not pairs).

```text
TRILL 2400Hz 3200Hz 40ms 8
TRILL E5 F#5 1/16 6
```

> **Expansion note:** during validation the parser expands each `TRILL` into its `N` elementary tone steps; all count toward the `1000`-instruction limit.

---

## 7. Technical limits, safety and non-blocking warnings

### Blocking limits (raise a validation error)

| Constraint | Limit |
|---|---|
| File size | Max `64 KiB` (`65,536` bytes) |
| Minimum audible instructions | At least `1` non-`REST` instruction |
| Total instructions (after `TRILL` expansion) | Max `1000` |
| Single-pass total duration | Max `120 s` (`120,000 ms`) |
| Frequency | `200–5000 Hz` |
| Musical octaves | `1–8` (within the frequency range above) |
| Single instruction duration | `10–10000 ms` |
| `SWEEP` duration | `50–10000 ms` |
| `TRILL` step / repetitions | Max `2000 ms` / `2–200` repetitions |
| Notes per chord | `2–4` |
| `bpm` / `repeat` | `30–300` / `1–100` |
| `Continuous loop` / `repeat` playback cap | Automatic `10-minute` (`600 s`) safety limit |

### Non-blocking warnings (file remains valid and playable)
1. **Frequencies below `2000 Hz`:** the MH-FMD passive buzzer peaks acoustically between `2000` and `5000 Hz`. Lower notes (`200–1999 Hz`) are fully supported for melodies, just slightly quieter on the buzzer (full volume on Bluetooth).
2. **Chords present:** reminds you that chords play polyphonically on Bluetooth and as a chiptune arpeggio on the buzzer.

### Bluetooth synthesis details
- On Bluetooth, `pattern_player.py` synthesizes a temporary 16-bit PCM WAV in `/tmp/wallclock/audio/` matching the BlueALSA sample rate and channel count, applying a **`3 ms` fade-in / fade-out** per tone/chord/sweep to prevent clicks or pops.
- For `repeat > 1` or `Continuous loop`, the WAV is synthesized **once** and reused across passes, then deleted on completion.

---

## 8. Ready-to-use examples

### Example 1 — Crisp hourly chime for buzzer (in `ms`)
```text
# Classic '80s digital watch double beep
name = Classic Hourly Beep
description = Short double chime optimized for GPIO18 buzzer
repeat = 1

4000Hz 55ms
REST 75ms
4000Hz 55ms
```

### Example 2 — Musical melody with `bpm`, notes and rests
```text
# Short C-major melodic chime
name = Melodic Chime
description = Ascending arpeggio at 132 BPM
bpm = 132

C5 1/8
E5 1/8
G5 1/8
C6 1/4.
REST 1/8
G5 1/8
C6 1/2
```

### Example 3 — Advanced effects (`SWEEP`, `TRILL` and chords)
```text
# Rising sweep + trill + closing chord
name = WallClock Effects Demo
description = Example with SWEEP, TRILL and polyphonic chord
bpm = 140
repeat = 2

SWEEP 1200Hz 2800Hz 250ms
REST 80ms
TRILL 2400Hz 3000Hz 45ms 8
REST 120ms
C5+E5+G5 1/2
```

---

## 9. Creating, validating and testing patterns

### From the Web UI (`/patterns.html`)
1. Open **Patterns** and press **+ New** (or upload `.txt` files via **+ Upload (.txt)**).
2. Use the touch-friendly editor with quick snippet buttons and live **Validate**.
3. Save and test immediately via **BUZZER** or **BT** (optionally with **Continuous loop**).
4. Assign your pattern to hourly chimes, per-hour overrides or Uptime Kuma alerts in **Advanced Settings → Default sounds / Overrides**, or to any alarm/timer in **Alarms & Timer (`/alarms.html`)**.

### From terminal / SSH
```bash
# Validate syntax, duration, instruction count and warnings
python3 audio/pattern_parser.py audio/media/patterns/my-pattern.txt

# Test playback on buzzer, Bluetooth or auto
python3 audio/pattern_player.py buzzer audio/media/patterns/my-pattern.txt
python3 audio/pattern_player.py bluetooth audio/media/patterns/my-pattern.txt
python3 audio/pattern_player.py auto audio/media/patterns/my-pattern.txt --once
```
