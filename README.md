# Octapad

A computer-driven 8-pad drum trigger. Hardware (Arduino Nano + 8 piezo pads)
reads hits and streams them over USB serial; a Python program turns them into
sound. A **mock mode** lets you play from the computer keyboard with no
hardware attached.

## Architecture

```
[8 piezo pads] -> [Arduino Nano] --USB serial--> [Python app] -> [computer audio]
                     H,pad,velocity
```

- **Firmware** ([firmware/octapad_nano/octapad_nano.ino](firmware/octapad_nano/octapad_nano.ino)):
  reads A0..A7, detects hits + velocity, sends `H,<pad>,<velocity>` lines.
- **Python** (`octapad/`): reads events (serial or keyboard) and plays samples
  with velocity-scaled volume and polyphony.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python tools/generate_sounds.py     # creates the default kit under sounds/kit01
```

> Note: `requirements.txt` uses `pygame-ce` (a drop-in `pygame` replacement)
> because it ships wheels for newer Python versions.

## Run

Mock mode (keyboard) — pads map to **A S D F Z X C V**:

```bash
python -m octapad --mode mock
```

Live mode (hardware):

```bash
python -m octapad --mode live --port /dev/tty.usbserial
```

Options: `--kit <folder>` to pick a kit under `sounds/`. Press `Esc` to quit.
Keyboard input also works in live mode, which is handy for testing.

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
