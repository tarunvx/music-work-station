import os
import tempfile

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

pygame.mixer.pre_init(44100, -16, 2, 256)
pygame.init()

from octapad import config
from octapad.app import OctapadApp
from octapad.banks import Bank, BankStore
from octapad.sequencer import Event, Sequence, SequenceStore

app = OctapadApp(mode="mock")
tmp = tempfile.mkdtemp()
app.seq_store = SequenceStore(directory=os.path.join(tmp, "sequences"))
app.bank_store = BankStore(directory=os.path.join(tmp, "banks"))
app.bank = Bank(name="Bank-Test")

# --- countdown toggle: off -> R records immediately ---
assert app.countdown_enabled
app.on_control(config.ACTION_COUNTDOWN_TOGGLE)
assert not app.countdown_enabled
app.on_control(config.ACTION_RECORD)
assert app.recorder.active and app._countdown_left == 0, "no lead-in when disabled"
app.on_hit(0, 100)

# --- quant off: raw length kept on stop ---
app.on_control(config.ACTION_QUANT_TOGGLE)  # quant ON -> OFF
assert not app.quantize_enabled
app.on_control(config.ACTION_STOP)
raw = app.pending.duration
assert raw > 0
# grid label reflects OFF via status; toggling ON re-quantizes the pending live
app.bpm = 120
app.pending = Sequence(events=[Event(0.3, 0, 100), Event(2.6, 1, 100)], duration=5.0, bpm=120)
app.on_control(config.ACTION_QUANT_TOGGLE)  # OFF -> ON, applies now (grid = 1 bar)
assert app.quantize_enabled
assert app.pending.events[0].t == 0.0, "head trimmed on enable"
assert app.pending.duration == 4.0, app.pending.duration  # 2.6->grid 1 bar

# --- grid levels are the 4 requested ---
labels = []
for _ in range(4):
    labels.append(app._grid_label())
    app.on_control(config.ACTION_QUANT_CYCLE)
assert set(labels) == {"1/4 bar", "1/2 bar", "1 bar", "2 bars"}, labels
print("levels:", labels)

app._shutdown()
print("TOGGLE TEST PASSED")
