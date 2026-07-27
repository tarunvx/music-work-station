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

Options: `--kit <folder>` to pick a kit under `sounds/`. Press `Esc` to quit.
Keyboard input also works in live/midi modes, which is handy for testing.

### MIDI note map (General MIDI drums, channel 10)

| Pad | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|-----|---|---|---|---|---|---|---|---|
| Sound | Kick | Snare | Hat-C | Hat-O | Tom-L | Tom-M | Clap | Crash |
| Note | 36 | 38 | 42 | 46 | 45 | 47 | 39 | 49 |

## Custom sounds

Each kit is a folder `sounds/<kit>/pad1.wav … pad8.wav`. Drop in your own WAV
files (44.1 kHz recommended) or run `python tools/generate_sounds.py <kit>` to
synthesize a new default set.

## Pad wiring (per pad)

```
piezo(+) --> Ax
piezo(+) --> 1M ohm  --> GND      (sensitivity / charge bleed)
piezo(+) --> 5.1V zener --> GND   (clamp spikes; cathode to Ax)
piezo(-) --> GND
```
