# Octapad

A computer-driven 8-pad drum trigger. Hardware (Arduino Nano + 8 piezo pads)
reads hits and streams them over USB serial; a Python program turns them into
sound. A **mock mode** lets you play from the computer keyboard with no
hardware attached.

## Architecture

```
[8 piezo pads] -> [Arduino Nano] --USB serial--> [Python app] -> audio OR MIDI
                     H,pad,velocity                              (local)   (to DAW)
```

- **Firmware** ([firmware/octapad_nano/octapad_nano.ino](firmware/octapad_nano/octapad_nano.ino)):
  reads A0..A7, detects hits + velocity, sends `H,<pad>,<velocity>` lines.
  The firmware is identical for every mode — the computer decides what to do
  with each hit.
- **Python** (`octapad/`): reads events (serial or keyboard) and either plays
  samples locally or forwards them to a DAW as MIDI notes.

## Requirements

Python **3.12** (python-rtmidi has no safe wheels for 3.14 yet).

## Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tools/generate_sounds.py     # creates the default kit under sounds/kit01
```

> Note: `requirements.txt` uses `pygame-ce` (a drop-in `pygame` replacement)
> because it ships wheels for newer Python versions.

## Run

Three modes. Mock and live play sound locally; midi sends notes to a DAW.

Mock mode (keyboard) — pads map to **A S D F Z X C V**:

```bash
python -m octapad --mode mock
```

Live mode (hardware -> local audio):

```bash
python -m octapad --mode live --port /dev/tty.usbserial
```

MIDI mode (hardware -> DAW). Opens a virtual MIDI port named `Octapad` that
FL Studio (or any DAW) can select as a MIDI input:

```bash
python -m octapad --mode midi --port /dev/tty.usbserial
python -m octapad --mode midi            # no --port: test routing with the keyboard
python -m octapad --list-midi-ports      # show available MIDI outputs
```

On Windows there are no virtual ports — create a loopMIDI port and connect to it:

```bash
python -m octapad --mode midi --port COM3 --no-virtual-midi --midi-port "loopMIDI Port"
```

Options: `--kit <folder>` to pick a kit under `sounds/`. `--bank <name>` to load
a specific bank at startup. Press `Esc` to quit. Keyboard input also works in
live/midi modes, which is handy for testing.

### MIDI note map (General MIDI drums, channel 10)

| Pad | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|-----|---|---|---|---|---|---|---|---|
| Sound | Kick | Snare | Hat-C | Hat-O | Tom-L | Tom-M | Clap | Crash |
| Note | 36 | 38 | 42 | 46 | 45 | 47 | 39 | 49 |

## Sequencer

Record loops of pad hits, audition them, and assign them to pads. Sequences
store *pad events* (not raw MIDI), so a recorded loop plays back correctly in
any mode. Everything works from the keyboard or, if wired, from the matching
hardware buttons (sent as `C,<code>` over serial).

### Controls

| Key | Button code | Action |
|-----|-------------|--------|
| `R` | `C,R` | Start recording (after a 4-count countdown) |
| `E` | `C,E` | Stop — ends recording, or stops audition/loop |
| `P` | `C,P` | Play the pending take once |
| `L` | `C,L` | Loop the pending take (press again to stop) |
| `B` then a pad | `C,B` then a pad | Save the take and assign it to that pad |
| `Backspace`/`Delete` | `C,D` | Discard the pending take |
| `Tab` | `C,M` | Toggle Instrument ↔ Launch mode |
| `↑` / `↓` | `C,+` / `C,-` | Tempo up / down (5 BPM steps) |
| `←` / `→` | `C,<` / `C,>` | Previous / next drum kit |
| `Q` | `C,Q` | Cycle the quantization grid (¼ → ½ → 1 → 2 bars) |
| `W` | `C,W` | Quantization on / off |
| `N` | `C,N` | Countdown (count-in) on / off |

### Tempo

Each sequence stores its own tempo. `↑`/`↓` change the BPM and rescale the
timing of the current target, then persist it, so a sequence always replays at
its stored tempo:

- With a **pending** take, the arrows retune it before you assign it.
- In **Launch mode**, the last-selected pad (white outline) is the target; its
  sequence file is re-saved and, if looping, restarts at the new tempo.
- With no target, the arrows set the tempo for the next recording (the count-in
  also follows the tempo).

### Kits

`←`/`→` load the previous/next kit folder under `sounds/` live (audio modes).
The current kit is shown in the status line.

### Loop length (quantization)

When you stop recording, the loop is **snapped to a grid** at the current
tempo. Because recording starts on your first hit (`t=0`), there is no leading
slop to begin with; quantization then trims the **tail** — the length is
anchored on your last hit rather than on when you press `E`, snapped to the
grid. A late final hit that lands in a further grid unit extends the loop
instead of being clipped. Set `QUANTIZE_LOOP = False` in
[octapad/config.py](octapad/config.py) (or press `W`) to keep the exact
recorded length.

If the tail still feels long, press `Q` to **cycle the grid** (¼ → ½ → 1 → 2
bars). It re-quantizes the current take — or the selected loop while it plays —
so you can tighten the trim by ear; a finer grid cuts closer to the last hit.

Press `W` to turn **quantization on/off** and `N` to turn the **countdown
on/off** at runtime (both default on via `QUANTIZE_LOOP` / `COUNTDOWN_ENABLED` in
[octapad/config.py](octapad/config.py)). With quantization **off**, no trimming
is applied — the loop is exactly what you recorded, so you sync start (`R`) and
stop (`E`) yourself. With the countdown **off**, `R` starts recording
immediately with no lead-in. The current grid and both states are shown in the
status line.

### Workflow

1. Press `R` to **arm** recording. Recording starts on your **first pad hit**,
   so any delay between pressing `R` and playing adds no leading silence
   (`t=0` is the first hit). With the countdown on, the lead-in plays first.
2. Press `E` to stop — you control the tail. The take is held as **PENDING**.
3. Audition it: `P` plays once, `L` loops. `E` stops playback.
4. Keep it: press `B` then a pad key (e.g. `S`) — it's saved to
   `sequences/seq_NNN.json` and mapped to that pad in the active bank.
   Or press `Delete` to discard it.
5. Switch to **Launch mode** with `Tab`: pads that have a mapped sequence
   light green and toggle their loop on/off when pressed; empty pads still drum.

### Banks and files

- Recordings: `sequences/seq_NNN.json` — `{duration, events:[{t,pad,velocity}]}`.
- Banks: `banks/Bank-X.json` — a pad → sequence-file map. Edit by hand to
  rename or reassign sequences.
- The last active bank is remembered in `banks/_active.txt`; override with
  `--bank Bank-B`. Create as many banks as you like.

### Fixing older sequences

Sequences recorded before the current timing rules may have leading silence.
Retrofit them with:

```bash
python tools/fix_sequences.py --dry-run     # preview changes to all
python tools/fix_sequences.py               # trim leading silence (first hit -> t=0)
python tools/fix_sequences.py --grid 4      # also snap the tail to a 1-bar grid
python tools/fix_sequences.py seq_001.json  # a single file
```

### Musically quantizing hits

If a loop was played loosely (not to a click), snap each hit to a musical grid
so the drums land in time. `--notes` sets the grid; `--strength` (0..1) blends
toward it (1.0 = hard snap, ~0.8 keeps some feel); `--auto-bpm` estimates the
tempo from the hits first; `--verbose` prints each hit's move; `--dry-run`
previews. Always preview first, then apply.

```bash
python tools/fix_sequences.py seq_002.json --notes 1/8 --verbose --dry-run
python tools/fix_sequences.py --notes 1/16                 # snap all to 16ths
python tools/fix_sequences.py --notes 1/16 --strength 0.85 # keep a little feel
python tools/fix_sequences.py --notes 1/16 --auto-bpm      # guess tempo, then snap
python tools/fix_sequences.py --notes 1/8 --grid 4         # tighten hits + 1-bar loop
```

Grid values: `1/4 1/8 1/16 1/32 1/8T 1/16T` (or a number = steps per beat).
Quantizing is relative to the sequence tempo, so set the right BPM (`--bpm`) or
use `--auto-bpm` if the stored tempo is off.

## Custom sounds

Each kit is a folder `sounds/<kit>/pad1.wav … pad8.wav`. Drop in your own WAV
files (44.1 kHz recommended) or run `python tools/generate_sounds.py <kit> [pitch]`
to synthesize a new set (e.g. `... kit02 1.3` for a higher-pitched kit). Switch
kits at runtime with the `←`/`→` keys.

## Tests

```bash
python tests/test_octapad.py     # or: pytest tests/
```

## Pad wiring (per pad)

```
piezo(+) --> Ax
piezo(+) --> 1M ohm  --> GND      (sensitivity / charge bleed)
piezo(+) --> 5.1V zener --> GND   (clamp spikes; cathode to Ax)
piezo(-) --> GND
```

Optional control buttons wire to `D2..D12` and GND (`INPUT_PULLUP`), in the
order R E P L B D M + - < >.
