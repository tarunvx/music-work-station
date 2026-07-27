"""Central configuration: pad layout, key mapping, serial and audio defaults."""

import os

import pygame

# Number of pads on the octapad.
NUM_PADS = 8

# MIDI-style velocity range used everywhere (1..127).
MIN_VELOCITY = 1
MAX_VELOCITY = 127

# Default velocity used for keyboard (mock) hits, since a key press has no force.
MOCK_VELOCITY = 110

# --- Sound kits -----------------------------------------------------------
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOUNDS_DIR = os.path.join(PROJECT_ROOT, "sounds")
DEFAULT_KIT = "kit01"

# Human-friendly labels for each pad (purely cosmetic, shown in the UI).
PAD_LABELS = [
    "Kick",
    "Snare",
    "Hat-C",
    "Hat-O",
    "Tom-L",
    "Tom-M",
    "Clap",
    "Crash",
]

# --- Mock-mode keyboard mapping ------------------------------------------
# Keys A S D F  ->  pads 1-4 (top row)
# Keys Z X C V  ->  pads 5-8 (bottom row)
# Values are 0-based pad indices.
KEY_MAP = {
    pygame.K_a: 0,
    pygame.K_s: 1,
    pygame.K_d: 2,
    pygame.K_f: 3,
    pygame.K_z: 4,
    pygame.K_x: 5,
    pygame.K_c: 6,
    pygame.K_v: 7,
}

# The key character shown on each pad in the UI, in pad order.
PAD_KEYS = ["A", "S", "D", "F", "Z", "X", "C", "V"]

# --- Serial (live mode) defaults -----------------------------------------
SERIAL_BAUD = 115200
# Common default device names per platform; overridable via --port.
DEFAULT_PORT_HINTS = ["/dev/tty.usbserial", "/dev/ttyUSB0", "/dev/ttyACM0", "COM3"]

# --- Audio ----------------------------------------------------------------
AUDIO_FREQUENCY = 44100
AUDIO_BUFFER = 256  # small buffer -> lower latency; raise if audio glitches
MIXER_CHANNELS = 32  # polyphony: how many sounds can overlap

# --- MIDI (midi mode) -----------------------------------------------------
# Name of the virtual MIDI port the DAW (e.g. FL Studio) listens to.
DEFAULT_MIDI_PORT = "Octapad"
# MIDI channel is 0-based here; 9 == channel 10, the General MIDI drum channel.
MIDI_CHANNEL = 9
# How long (ms) after note-on to send note-off. Drums are one-shots, so short.
MIDI_NOTE_MS = 40
# Pad -> MIDI note, using General MIDI percussion notes (match PAD_LABELS order):
# Kick, Snare, Closed Hat, Open Hat, Low Tom, Mid Tom, Clap, Crash.
MIDI_NOTES = [36, 38, 42, 46, 45, 47, 39, 49]
