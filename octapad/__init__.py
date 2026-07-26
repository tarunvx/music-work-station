"""Octapad: a computer-driven 8-pad drum trigger.

The hardware (Arduino Nano) reads 8 piezo pads and streams hit events over
USB serial. The Python program turns those events into audio. A mock mode
lets you play from the computer keyboard with no hardware attached.
"""

__version__ = "0.1.0"
