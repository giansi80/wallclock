# Guida al linguaggio dei Pattern sonori (`.txt`)

> **Lingua / Language:** [English (PATTERNS.md)](PATTERNS.md) · **Italiano**

WallClock integra un piccolo linguaggio dichiarativo in testo semplice (`.txt`) pensato per **comporre, sperimentare e condividere** suonerie orarie, jingle, melodie chiptune e allarmi personalizzati, riproducibili sia sul **buzzer passivo PWM (GPIO18)** sia su uno **speaker Bluetooth A2DP**.

Tutte le regole descritte in questa guida corrispondono esattamente alla grammatica implementata nel validatore [audio/pattern_parser.py](../audio/pattern_parser.py) e nel motore di riproduzione [audio/pattern_player.py](../audio/pattern_player.py).

---

## 1. Dove vanno salvati e regole generali del file

- **Directory:** `audio/media/patterns/` (nessuna sottocartella; i file devono trovarsi direttamente nella cartella).
- **Estensione:** solo `.txt`.
- **Codifica:** testo puro **UTF-8** (sono accettati sia BOM sia fine riga Windows `\r\n` o Linux `\n`; non sono ammessi byte binari).
- **Dimensione massima:** `64 KiB` (`65.536` byte).
- **Righe vuote:** ignorate liberamente (utili per separare battute o sezioni della melodia).
- **Commenti:** qualsiasi riga che inizia con `#` (anche dopo spazi iniziali) viene ignorata.
  - **Attenzione:** non sono ammessi commenti *inline* a fine riga (es. `C5 1/4 # nota` genera errore; metti il commento sulla riga precedente).
- **Maiuscole/minuscole:** i nomi delle chiavi, delle note, delle unità (`Hz`, `ms`) e delle parole chiave (`REST`, `SWEEP`, `TRILL`) sono **case-insensitive** (`Do5`, `DO5` e `do5` sono equivalenti).

---

## 2. Struttura di un file pattern

Ogni file è diviso in **due blocchi ordinati**:

```text
# 1. Blocco METADATI (obbligatoriamente prima della prima istruzione sonora)
name = Nome del pattern
description = Descrizione opzionale
bpm = 120
repeat = 1

# 2. Blocco ISTRUZIONI SONORE (una istruzione per riga)
<istruzione 1>
<istruzione 2>
...
```

> **Regola d'ordine:** tutte le righe `chiave = valore` devono comparire **prima** della prima nota, pausa o effetto. Dichiarare un metadato dopo la prima istruzione sonora (o dichiarare due volte lo stesso metadato) produce un errore di validazione.

---

## 3. Metadati disponibili

| Chiave | Obbligatoria | Tipo / Intervallo | Default | Descrizione |
|---|---|---|---|---|
| `name` | **Sì** | Testo, `1–80` caratteri | — | Nome visualizzato nella pagina Patterns e nei selettori suoni |
| `description` | No | Testo, `0–240` caratteri | *(vuoto)* | Breve nota descrittiva mostrata sotto il titolo |
| `bpm` | No | Intero `30–300` | *(non impostato)* | Tempo musicale in battiti al minuto; **necessario** per usare le durate musicali frazionarie (`1/4`, `1/8`, ecc.) |
| `repeat` | No | Intero `1–100` | `1` | Numero di ripetizioni consecutive nella riproduzione manuale dalla pagina Patterns |

> **Nota su `repeat` negli eventi automatici:** quando un pattern viene assegnato a **Segnale orario**, **Allarme PENDING** o **Allarme DOWN** nelle *Impostazioni avanzate*, WallClock avvia il riproduttore con `--once` e **ignora `repeat`** (esegue il pattern esattamente 1 volta, mentre per `DOWN` è il motore eventi a gestirne il richiamo periodico ogni 30 s).

---

## 4. Come esprimere l'altezza sonora (`<pitch>`)

Ogni volta che un'istruzione richiede un suono (`<pitch>`), puoi indicarlo in **due modi intercambiabili** (anche all'interno dello stesso file o dello stesso accordo):

### A. Frequenza esplicita in Hertz (`<n>Hz`)
- Formato: numero intero o decimale (fino a 2 cifre decimali) seguito da `Hz` **senza spazi**.
- Esempi validi: `440Hz`, `2000Hz`, `2637.02Hz`, `3500hz`.
- Intervallo ammesso: **`200–5000 Hz`**.
- `0Hz` non è consentito: per il silenzio usa sempre `REST`.

### B. Nota musicale (notazione inglese o italiana)
- Formato: `<nota>[# | b]<ottava>` **senza spazi**.
- **Nomi ammessi:**
  - Inglese: `C`, `D`, `E`, `F`, `G`, `A`, `B`
  - Italiana: `Do`, `Re`, `Mi`, `Fa`, `Sol`, `La`, `Si`
- **Alterazioni opzionali:** `#` (diesis, +1 semitono) oppure `b` (bemolle, −1 semitono).
- **Ottava:** intero da `1` a `8`, purché la frequenza risultante rientri nell'intervallo hardware **`200–5000 Hz`** (in pratica da `G#3` / `Sol#3` ≈ `207,65 Hz` fino a `D#8` / `Re#8` ≈ `4978,03 Hz`).
- **Intonazione:** temperamento equabile standard con `A4` / `La4 = 440 Hz` (nota MIDI `69`).

#### Tabella rapida note ↔ frequenze utili per WallClock

| Nota (EN / IT) | Frequenza (Hz) | Resa sul buzzer MH-FMD |
|---|---|---|
| `C4` / `Do4` | `261,63 Hz` | Udibile (sotto banda ottimale) |
| `A4` / `La4` | `440,00 Hz` | Udibile (sotto banda ottimale) |
| `C5` / `Do5` | `523,25 Hz` | Buona per melodie |
| `C6` / `Do6` | `1046,50 Hz` | Chiara e brillante |
| `C7` / `Do7` | `2093,00 Hz` | **Ottimale** (`2000–5000 Hz`) |
| `E7` / `Mi7` | `2637,02 Hz` | **Ottimale** (`2000–5000 Hz`) |
| `A7` / `La7` | `3520,00 Hz` | **Ottimale** (`2000–5000 Hz`) |
| `C8` / `Do8` | `4186,01 Hz` | **Ottimale** (`2000–5000 Hz`) |

---

## 5. Come esprimere la durata (`<durata>`)

Ogni istruzione richiede una durata, esprimibile in **millisecondi** oppure (se `bpm` è stato dichiarato nei metadati) in **frazioni musicali**. I due formati possono anche coesistere nello stesso file.

### A. Millisecondi (`<n>ms`)
- Sempre disponibili, anche senza `bpm`.
- Intervallo ammesso: **`10–10000 ms`** (da 10 millisecondi a 10 secondi).
- Esempi: `30ms`, `120ms`, `500ms`, `1500ms`.

### B. Frazioni musicali (richiedono `bpm = ...`)
- Valori ammessi: `1` (semibreve / 4 battiti), `1/2` (minima), `1/4` (semiminima = 1 battito), `1/8` (croma), `1/16` (semicroma), `1/32` (biscroma).
- **Punto di valore opzionale `.`** alla fine della frazione (es. `1/4.`, `1/8.`): aumenta la durata del **50%** (`× 1,5`).
- Formula applicata dal parser:
  `durata_ms = round((60000 / bpm) × 4 × frazione × (1,5 se punto))`
- La durata risultante in millisecondi deve comunque rientrare in **`10–10000 ms`**.

#### Esempio di conversione a `bpm = 120`

| Simbolo | Nome musicale | Durata a 120 BPM | Con punto (`.`) |
|---|---|---|---|
| `1` | Intero (4/4) | `2000 ms` | `3000 ms` |
| `1/2` | Metà | `1000 ms` | `1500 ms` |
| `1/4` | Quarto (1 battito) | `500 ms` | `750 ms` |
| `1/8` | Ottavo | `250 ms` | `375 ms` |
| `1/16` | Sedicesimo | `125 ms` | `188 ms` |
| `1/32` | Trentaduesimo | `62 ms` | `94 ms` |

---

## 6. Le 5 istruzioni del linguaggio

Ogni riga del blocco istruzioni deve avere **una** delle seguenti forme (elementi separati da spazi):

### 1. Tono singolo
```text
<pitch> <durata>
```
Suona una singola nota o frequenza per la durata indicata.

```text
2000Hz 40ms
La4 1/4
F#5 1/8.
```

### 2. Pausa (`REST`)
```text
REST <durata>
```
Inserisce un intervallo di silenzio (spegne il PWM sul buzzer; inserisce campioni nulli su Bluetooth).

```text
REST 120ms
REST 1/8
```

### 3. Accordo (`+`)
```text
<pitch1>+<pitch2>[+<pitch3>[+<pitch4>]] <durata>
```
Combina da **2 a 4** note o frequenze separate dal segno `+` (**senza spazi** attorno al `+`). Eventuali duplicati vengono rimossi automaticamente.

```text
C5+E5+G5 1/2
Do5+Mi5+Sol5+Si5 600ms
2000Hz+2500Hz 150ms
```

**Differenza tra Bluetooth e Buzzer:**
- **Speaker Bluetooth:** vera **polifonia** (le sinusoidi vengono sommate e normalizzate per evitare saturazione).
- **Buzzer PWM GPIO18:** essendo monofonico, l'accordo viene reso con un **arpeggio rapido in stile chiptune** che alterna le note ogni `30 ms`.

### 4. Glissato continuo (`SWEEP`)
```text
SWEEP <pitch_inizio> <pitch_fine> <durata>
```
Esegue una transizione continua dalla frequenza iniziale a quella finale (crescente o decrescente).
- Durata minima: **`50 ms`** (massima `10000 ms`).

```text
SWEEP 1000Hz 3000Hz 300ms
SWEEP Do6 Sol5 1/2
```

**Differenza tra Bluetooth e Buzzer:**
- **Speaker Bluetooth:** chirp continuo con accumulo di fase fluido.
- **Buzzer PWM GPIO18:** variazione progressiva della frequenza PWM a passi di `15 ms`.

### 5. Trillo alternato (`TRILL`)
```text
TRILL <pitch1> <pitch2> <durata_passo> <ripetizioni>
```
Alterna rapidamente due note/frequenze (`pitch1`, `pitch2`, `pitch1`, ...) per il numero indicato di passi.
- `<durata_passo>`: durata di ciascun singolo passo (in `ms` o frazione musicale; **massimo `2000 ms`**).
- `<ripetizioni>`: intero da **`2` a `200`** (numero totale di note generate, non di coppie).

```text
TRILL 2400Hz 3200Hz 40ms 8
TRILL E5 F#5 1/16 6
```

> **Nota sull'espansione:** durante la validazione il parser espande ogni `TRILL` nelle sue `N` istruzioni di tono elementari; tutte contribuiscono al limite massimo di `1000` istruzioni totali.

---

## 7. Limiti tecnici, sicurezza e avvisi non bloccanti

### Limiti bloccanti (generano errore di validazione)

| Vincolo | Limite |
|---|---|
| Dimensione file | Max `64 KiB` (`65.536` byte) |
| Istruzioni sonore minime | Almeno `1` istruzione non-`REST` |
| Istruzioni totali (dopo espansione `TRILL`) | Max `1000` |
| Durata totale per singolo passaggio | Max `120 s` (`120.000 ms`) |
| Frequenza | `200–5000 Hz` |
| Ottave musicali | `1–8` (nei limiti di frequenza sopra) |
| Durata singola istruzione | `10–10000 ms` |
| Durata `SWEEP` | `50–10000 ms` |
| Passo `TRILL` / ripetizioni `TRILL` | Max `2000 ms` / `2–200` ripetizioni |
| Note per accordo | `2–4` |
| `bpm` / `repeat` | `30–300` / `1–100` |
| Sicurezza `Loop continuo` / `repeat` in riproduzione | Max `10 minuti` (`600 s`) automatici |

### Avvisi non bloccanti (il file è valido e riproducibile)
Il validatore segnala due avvisi informativi (mostrati come badge/messaggi nella pagina `/patterns.html` e da CLI):
1. **Frequenze sotto `2000 Hz`:** il modulo buzzer passivo MH-FMD ha la massima efficienza acustica tra `2000` e `5000 Hz`. Le note più basse (da `200` a `1999 Hz`) sono comunque pienamente supportate per suonare melodie musicali, ma avranno un volume leggermente inferiore sul buzzer (mentre su Bluetooth suonano a pieno volume).
2. **Presenza di accordi:** ricorda che l'accordo sarà polifonico su Bluetooth e arpeggiato (stile chiptune) sul buzzer.

### Dettagli del motore audio Bluetooth
- Su Bluetooth, `pattern_player.py` sintetizza un file WAV PCM 16-bit temporaneo in `/tmp/wallclock/audio/` adattandosi automaticamente a frequenza di campionamento e canali negoziati con BlueALSA, applicando un **fade-in / fade-out di `3 ms`** per ogni nota/accordo/sweep così da eliminare clic o schiocchi allo speaker.
- In caso di `repeat > 1` o `Loop continuo`, il WAV viene generato **una sola volta** e riutilizzato per ogni passaggio, quindi eliminato al termine.

---

## 8. Esempi pronti da copiare e sperimentare

### Esempio 1 — Segnale orario cristallino per buzzer (in `ms`)
Ottimizzato nella banda `2000–5000 Hz` per la massima resa sul buzzer passivo MH-FMD:

```text
# Doppio bip stile orologio digitale anni '80
name = Bip Orario Classico
description = Doppio segnale breve ottimizzato per buzzer GPIO18
repeat = 1

4000Hz 55ms
REST 75ms
4000Hz 55ms
```

### Esempio 2 — Melodia musicale con `bpm`, note italiane e pause
```text
# Piccola frase musicale in Do maggiore
name = Rintocco Melodico
description = Breve arpeggio ascendente a 132 BPM
bpm = 132

Do5 1/8
Mi5 1/8
Sol5 1/8
Do6 1/4.
REST 1/8
Sol5 1/8
Do6 1/2
```

### Esempio 3 — Effetti avanzati (`SWEEP`, `TRILL` e accordi)
Ottimo per confrontare la resa tra **BUZZER** (arpeggio chiptune) e **BT** (polifonia piena):

```text
# Allarme progressivo seguito da accordo finale
name = Demo Effetti WallClock
description = Esempio con SWEEP, TRILL e accordo polifonico
bpm = 140
repeat = 2

SWEEP 1200Hz 2800Hz 250ms
REST 80ms
TRILL 2400Hz 3000Hz 45ms 8
REST 120ms
C5+E5+G5 1/2
```

---

## 9. Come creare, validare e provare un pattern

### Dalla Web UI (`/patterns.html`)
1. Apri la pagina **Patterns** e premi **Nuovo** (oppure carica uno o più file `.txt` con **Carica**).
2. Usa l'editor integrato (con pulsanti rapidi e pulsante **Verifica** live per controllare subito eventuali errori di riga).
3. Salva il file e ascoltalo subito con i tasti **BUZZER** o **BT** (anche in **Loop**).
4. Per usarlo come suoneria oraria, eccezione di una singola ora o allarme Uptime Kuma, vai su **Impostazioni → Impostazioni avanzate → Suoni predefiniti / Eccezioni**; puoi inoltre assegnarlo a qualsiasi sveglia o timer dalla pagina **Sveglie e Timer (`/alarms.html`)**.

### Da terminale / SSH
Puoi modificare i file direttamente in `audio/media/patterns/` e validarli o testarli con i comandi integrati:

```bash
# Validazione sintassi, durata, conteggio istruzioni ed eventuali avvisi
python3 audio/pattern_parser.py audio/media/patterns/mio-pattern.txt

# Riproduzione di prova su buzzer, Bluetooth oppure selezione automatica
python3 audio/pattern_player.py buzzer audio/media/patterns/mio-pattern.txt
python3 audio/pattern_player.py bluetooth audio/media/patterns/mio-pattern.txt
python3 audio/pattern_player.py auto audio/media/patterns/mio-pattern.txt --once
```
