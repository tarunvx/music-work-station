"""MIDI output: turns pad hits into MIDI notes for a DAW (e.g. FL Studio).

By default this opens a *virtual* MIDI port that the DAW can select as an input,
so no extra loopback driver is needed on macOS/Linux. On Windows, virtual ports
aren't supported by the backend, so connect to an existing port (e.g. a
loopMIDI port) with ``port_name`` and ``virtual=False``.

Each hit sends a ``note_on`` immediately and a ``note_off`` a short time later,
which is how a DAW expects a drum one-shot to be triggered.
"""

import threading

import mido

from . import config


def list_output_ports():
    """Return the names of MIDI output ports currently available."""
    return mido.get_output_names()


class MidiOutput:
    """Sends velocity-sensitive MIDI notes for each pad hit."""

    def __init__(
        self,
        port_name=config.DEFAULT_MIDI_PORT,
        virtual=True,
        channel=config.MIDI_CHANNEL,
        notes=None,
        note_ms=config.MIDI_NOTE_MS,
    ):
        self.channel = channel
        self.notes = notes if notes is not None else config.MIDI_NOTES
        self.note_ms = note_ms
        self._timers = []
        if virtual:
            self.port = mido.open_output(port_name, virtual=True)
            self.description = f"MIDI -> virtual port '{port_name}'"
        else:
            self.port = mido.open_output(port_name)
            self.description = f"MIDI -> port '{port_name}'"

    def play(self, pad, velocity=config.MAX_VELOCITY):
        """Trigger the MIDI note mapped to ``pad`` (0-based) at ``velocity``."""
        if not 0 <= pad < len(self.notes):
            return
        note = self.notes[pad]
        vel = max(1, min(127, int(velocity)))
        self.port.send(
            mido.Message("note_on", note=note, velocity=vel, channel=self.channel)
        )
        # Schedule the matching note_off so the DAW sees a complete note.
        timer = threading.Timer(self.note_ms / 1000.0, self._note_off, args=(note,))
        timer.daemon = True
        timer.start()
        self._timers = [t for t in self._timers if t.is_alive()]
        self._timers.append(timer)

    def _note_off(self, note):
        try:
            self.port.send(
                mido.Message("note_off", note=note, velocity=0, channel=self.channel)
            )
        except Exception:
            pass

    def close(self):
        for timer in self._timers:
            timer.cancel()
        try:
            for note in self.notes:  # all-notes-off safety
                self.port.send(
                    mido.Message("note_off", note=note, velocity=0, channel=self.channel)
                )
            self.port.close()
        except Exception:
            pass
