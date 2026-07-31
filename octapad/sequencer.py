"""Sequencer core: record pad hits over time, play them back, and persist.

Sequences store *pad events* (time, pad, velocity), not raw MIDI, so the same
sequence plays back identically whether the active output is local audio or
MIDI to a DAW. Playback runs on a background thread and calls an ``on_event``
callback for each hit.
"""

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field

from . import config


@dataclass
class Event:
    t: float  # seconds from the start of the sequence
    pad: int
    velocity: int


@dataclass
class Sequence:
    events: list = field(default_factory=list)
    duration: float = 0.0  # loop length in seconds (record start -> stop)
    name: str = ""
    bpm: float = config.DEFAULT_BPM  # tempo the stored timing corresponds to

    def to_dict(self):
        return {
            "name": self.name,
            "bpm": self.bpm,
            "duration": self.duration,
            "events": [asdict(e) for e in self.events],
        }

    @classmethod
    def from_dict(cls, data):
        events = [Event(e["t"], e["pad"], e["velocity"]) for e in data.get("events", [])]
        return cls(
            events=events,
            duration=data.get("duration", 0.0),
            name=data.get("name", ""),
            bpm=data.get("bpm", config.DEFAULT_BPM),
        )


def apply_bpm(sequence, new_bpm):
    """Rescale a sequence's timing to ``new_bpm`` in place (uniform tempo change)."""
    if new_bpm <= 0:
        return
    if sequence.bpm and sequence.bpm != new_bpm:
        factor = sequence.bpm / new_bpm
        for ev in sequence.events:
            ev.t *= factor
        sequence.duration *= factor
    sequence.bpm = new_bpm


def trim_head(sequence):
    """Shift events so the first hit is at t=0, removing leading silence."""
    if not sequence.events:
        return
    head = sequence.events[0].t
    if head > 0:
        for ev in sequence.events:
            ev.t -= head
        sequence.duration = max(0.0, sequence.duration - head)


def quantize_loop(sequence, grid_beats=config.BEATS_PER_BAR):
    """Snap the loop to a grid of ``grid_beats`` beats at the sequence tempo.

    Leading silence (a late first hit) is removed by shifting the first hit to
    t=0. The length is then anchored on the last hit, not on when Stop was
    pressed, so reaction time at both ends is discarded. A smaller grid trims
    the tail tighter; a late final hit that lands inside a further grid unit
    extends the loop rather than being clipped.
    """
    if not sequence.events or sequence.bpm <= 0 or grid_beats <= 0:
        return
    trim_head(sequence)
    beat = 60.0 / sequence.bpm
    unit = grid_beats * beat
    last = sequence.events[-1].t
    units = max(1, round(last / unit))
    tol = min(beat, unit) * 0.5
    if last - units * unit > tol:  # last hit sits in a further grid unit
        units += 1
    sequence.duration = units * unit


def quantize_events(sequence, subdivisions=4, strength=1.0):
    """Snap each hit toward a musical grid to tighten sloppy timing.

    ``subdivisions`` is grid steps per beat: 1 = quarter notes, 2 = eighths,
    4 = sixteenths, 3 = eighth triplets, 6 = sixteenth triplets. ``strength``
    (0..1) blends toward the grid so 1.0 is a hard snap and, say, 0.8 keeps a
    little human feel. Timing is relative to the sequence tempo.
    """
    if not sequence.events or sequence.bpm <= 0 or subdivisions <= 0:
        return
    step = (60.0 / sequence.bpm) / subdivisions
    strength = max(0.0, min(1.0, strength))
    for ev in sequence.events:
        snapped = round(ev.t / step) * step
        ev.t += (snapped - ev.t) * strength
    sequence.events.sort(key=lambda e: e.t)


def estimate_bpm(sequence, subdivisions=4, bpm_range=(60, 200), step_bpm=0.5):
    """Best-effort tempo estimate: the BPM whose grid the hits fall closest to.

    Useful when a loop was played freely without a click. Works better with more
    hits; short loops are ambiguous. Returns the sequence's current bpm if there
    is too little to go on.
    """
    onsets = sorted({round(e.t, 4) for e in sequence.events})
    if len(onsets) < 3:
        return sequence.bpm
    best_bpm, best_cost = sequence.bpm, float("inf")
    bpm = bpm_range[0]
    while bpm <= bpm_range[1]:
        step = (60.0 / bpm) / subdivisions
        # mean distance to the nearest grid line, as a fraction of a step (0..0.5)
        cost = sum(abs(t / step - round(t / step)) for t in onsets) / len(onsets)
        if cost < best_cost - 1e-9:
            best_cost, best_bpm = cost, bpm
        bpm += step_bpm
    return round(best_bpm, 1)


class Recorder:
    """Captures pad hits with timestamps.

    ``start`` only *arms* the recorder; the clock (t=0) begins on the first
    recorded hit, so any delay between pressing Record and the first hit adds no
    leading silence.
    """

    def __init__(self):
        self._start = None
        self._armed = False
        self._events = []

    @property
    def active(self):
        return self._armed or self._start is not None

    @property
    def waiting(self):
        """True while armed but not yet triggered by the first hit."""
        return self._armed and self._start is None

    def start(self):
        self._armed = True
        self._start = None
        self._events = []

    def record(self, pad, velocity):
        if not self.active:
            return
        if self._start is None:  # first hit anchors t=0
            self._start = time.perf_counter()
            self._armed = False
            self._events.append(Event(0.0, pad, velocity))
            return
        self._events.append(Event(time.perf_counter() - self._start, pad, velocity))

    def stop(self):
        """Finish recording and return the captured :class:`Sequence`."""
        if not self.active:
            return None
        duration = 0.0 if self._start is None else time.perf_counter() - self._start
        seq = Sequence(events=self._events, duration=duration)
        self._start = None
        self._armed = False
        self._events = []
        return seq


class SequencePlayer:
    """Plays a sequence on a background thread, once or looping."""

    def __init__(self, sequence, on_event, loop=False):
        self.sequence = sequence
        self.on_event = on_event
        self.loop = loop
        self._stop = threading.Event()
        self._thread = None

    @property
    def playing(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.5)

    def _run(self):
        while not self._stop.is_set():
            t0 = time.perf_counter()
            for ev in self.sequence.events:
                delay = ev.t - (time.perf_counter() - t0)
                if delay > 0 and self._stop.wait(delay):
                    return
                if self._stop.is_set():
                    return
                self.on_event(ev.pad, ev.velocity)
            # Hold out the remaining loop length so timing stays consistent.
            remaining = self.sequence.duration - (time.perf_counter() - t0)
            if remaining > 0 and self._stop.wait(remaining):
                return
            if not self.loop:
                return


class SequenceStore:
    """Loads and saves sequence JSON files under the sequences directory."""

    def __init__(self, directory=config.SEQUENCES_DIR):
        self.directory = directory
        os.makedirs(self.directory, exist_ok=True)

    def _next_name(self):
        i = 1
        while os.path.exists(os.path.join(self.directory, f"seq_{i:03d}.json")):
            i += 1
        return f"seq_{i:03d}.json"

    def save(self, sequence, filename=None):
        """Save a sequence and return its filename (auto-generated if omitted)."""
        filename = filename or self._next_name()
        sequence.name = os.path.splitext(filename)[0]
        path = os.path.join(self.directory, filename)
        with open(path, "w") as fh:
            json.dump(sequence.to_dict(), fh, indent=2)
        return filename

    def load(self, filename):
        path = os.path.join(self.directory, filename)
        with open(path) as fh:
            return Sequence.from_dict(json.load(fh))
