"""Input sources that produce pad-hit events.

Two sources are provided:

* :class:`SerialInput`  -- live mode; reads hit messages from the Arduino.
* keyboard              -- mock mode; handled directly in the app's event loop.

Both ultimately call an ``on_hit(pad, velocity)`` callback where ``pad`` is a
0-based index and ``velocity`` is in the range 1..127.

Serial protocol (one message per line, ASCII)::

    H,<pad>,<velocity>\n     # a pad hit; pad 1..8, velocity 1..127
    C,<code>\n               # a control button; code R/E/P/L/B/D/M

Hits map to ``on_hit`` and controls map to ``on_control(action)``.
"""

import threading

import serial

from . import config


def parse_hit(line):
    """Parse a serial line into ``(pad, velocity)`` or return ``None``.

    ``pad`` is converted from the firmware's 1-based index to 0-based.
    """
    line = line.strip()
    if not line or line[0] != "H":
        return None
    parts = line.split(",")
    if len(parts) != 3:
        return None
    try:
        pad = int(parts[1]) - 1
        velocity = int(parts[2])
    except ValueError:
        return None
    if not 0 <= pad < config.NUM_PADS:
        return None
    velocity = max(config.MIN_VELOCITY, min(config.MAX_VELOCITY, velocity))
    return pad, velocity


def parse_control(line):
    """Parse a ``C,<code>`` line into a control action string, or ``None``."""
    line = line.strip()
    if not line or line[0] != "C":
        return None
    parts = line.split(",")
    if len(parts) != 2:
        return None
    return config.CONTROL_CODE_MAP.get(parts[1].strip().upper())


class SerialInput:
    """Background thread that reads hit and control events over serial."""

    def __init__(self, port, on_hit, on_control=None, baud=config.SERIAL_BAUD):
        self.on_hit = on_hit
        self.on_control = on_control
        self._serial = serial.Serial(port, baud, timeout=0.1)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=1.0)
        try:
            self._serial.close()
        except Exception:
            pass

    def _run(self):
        while not self._stop.is_set():
            try:
                raw = self._serial.readline()
            except serial.SerialException:
                break
            if not raw:
                continue
            line = raw.decode(errors="ignore")
            hit = parse_hit(line)
            if hit is not None:
                self.on_hit(*hit)
                continue
            if self.on_control is not None:
                action = parse_control(line)
                if action is not None:
                    self.on_control(action)
