"""Tests for octapad: input parsing, sequencer, player, and banks.

Runs without audio/MIDI/display. Execute directly:

    python tests/test_octapad.py

or with pytest if installed:

    pytest tests/
"""

import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from octapad import config
from octapad.audio import list_kits
from octapad.banks import Bank, BankStore
from octapad.inputs import parse_control, parse_hit
from octapad.sequencer import (
    Event,
    Recorder,
    Sequence,
    SequencePlayer,
    SequenceStore,
    apply_bpm,
    estimate_bpm,
    quantize_events,
    quantize_loop,
    trim_head,
)


def test_parse_hit():
    assert parse_hit("H,3,97\n") == (2, 97)  # 1-based pad -> 0-based
    assert parse_hit("H,1,200\n") == (0, 127)  # velocity clamps to 127
    assert parse_hit("H,8,1") == (7, 1)
    assert parse_hit("H,9,50") is None  # pad out of range
    assert parse_hit("garbage") is None
    assert parse_hit("") is None


def test_parse_control():
    assert parse_control("C,R") == config.ACTION_RECORD
    assert parse_control("C,e\n") == config.ACTION_STOP  # case-insensitive
    assert parse_control("C,M") == config.ACTION_MODE
    assert parse_control("C,+") == config.ACTION_TEMPO_UP
    assert parse_control("C,-") == config.ACTION_TEMPO_DOWN
    assert parse_control("C,<") == config.ACTION_KIT_PREV
    assert parse_control("C,>") == config.ACTION_KIT_NEXT
    assert parse_control("C,Q") == config.ACTION_QUANT_CYCLE
    assert parse_control("C,W") == config.ACTION_QUANT_TOGGLE
    assert parse_control("C,N") == config.ACTION_COUNTDOWN_TOGGLE
    assert parse_control("C,?") is None
    assert parse_control("H,1,1") is None


def test_quant_grid_options():
    # 1/4, 1/2, 1, 2x bars expressed in beats
    assert config.QUANT_GRID_OPTIONS == [1, 2, 4, 8]


def test_sequence_roundtrip():
    seq = Sequence(
        events=[Event(0.0, 0, 100), Event(0.5, 3, 80)], duration=1.0, name="x", bpm=140
    )
    restored = Sequence.from_dict(seq.to_dict())
    assert restored.duration == 1.0
    assert restored.bpm == 140
    assert [(e.t, e.pad, e.velocity) for e in restored.events] == [(0.0, 0, 100), (0.5, 3, 80)]


def test_sequence_default_bpm():
    assert Sequence().bpm == config.DEFAULT_BPM
    assert Sequence.from_dict({"events": []}).bpm == config.DEFAULT_BPM


def test_apply_bpm():
    seq = Sequence(events=[Event(0.0, 0, 100), Event(1.0, 1, 100)], duration=2.0, bpm=120)
    apply_bpm(seq, 240)  # twice as fast -> times halved
    assert seq.bpm == 240
    assert seq.events[1].t == 0.5
    assert seq.duration == 1.0
    apply_bpm(seq, 120)  # back to original
    assert seq.events[1].t == 1.0
    assert seq.duration == 2.0


def test_list_kits():
    kits = list_kits()
    assert "kit01" in kits  # the default kit ships with the project


def test_quantize_loop():
    # 120 BPM, 4/4 -> beat 0.5s, bar 2.0s
    # ~1s reaction delay after a 2-bar phrase is dropped.
    seq = Sequence(events=[Event(0.0, 0, 100), Event(3.7, 1, 100)], duration=5.0, bpm=120)
    quantize_loop(seq, grid_beats=4)
    assert seq.duration == 4.0
    # a hit well into the 3rd bar extends the loop instead of clipping it
    seq2 = Sequence(events=[Event(0.0, 0, 100), Event(4.4, 1, 100)], duration=6.0, bpm=120)
    quantize_loop(seq2, grid_beats=4)
    assert seq2.duration == 6.0
    # a downbeat played slightly late does not add an empty bar
    seq3 = Sequence(events=[Event(0.0, 0, 100), Event(4.05, 1, 100)], duration=5.0, bpm=120)
    quantize_loop(seq3, grid_beats=4)
    assert seq3.duration == 4.0
    # empty sequences are left alone
    seq4 = Sequence(events=[], duration=3.3, bpm=120)
    quantize_loop(seq4, grid_beats=4)
    assert seq4.duration == 3.3


def test_quantize_loop_head():
    # a late first hit (leading silence) is shifted back to t=0
    seq = Sequence(events=[Event(0.5, 0, 100), Event(2.0, 1, 100)], duration=3.0, bpm=120)
    quantize_loop(seq, grid_beats=4)
    assert seq.events[0].t == 0.0
    assert abs(seq.events[1].t - 1.5) < 1e-9  # 2.0 - 0.5 head shift
    assert seq.duration == 2.0  # 1 bar


def test_trim_head():
    seq = Sequence(events=[Event(0.7, 0, 100), Event(1.5, 1, 90)], duration=2.2, bpm=120)
    trim_head(seq)
    assert seq.events[0].t == 0.0
    assert abs(seq.events[1].t - 0.8) < 1e-9
    assert abs(seq.duration - 1.5) < 1e-9  # 2.2 - 0.7 leading silence removed
    empty = Sequence(events=[], duration=1.0, bpm=120)
    trim_head(empty)  # no events -> unchanged
    assert empty.duration == 1.0


def test_quantize_events():
    # 120 BPM -> beat 0.5s; eighths (subdiv 2) step 0.25s
    seq = Sequence(
        events=[Event(0.0, 0, 100), Event(0.27, 1, 100), Event(0.62, 2, 100)],
        duration=1.0,
        bpm=120,
    )
    quantize_events(seq, subdivisions=2)
    assert [round(e.t, 3) for e in seq.events] == [0.0, 0.25, 0.5]


def test_quantize_events_strength():
    # half strength moves a hit only halfway to the grid line
    seq = Sequence(events=[Event(0.27, 0, 100)], duration=1.0, bpm=120)
    quantize_events(seq, subdivisions=2, strength=0.5)  # grid at 0.25
    assert abs(seq.events[0].t - 0.26) < 1e-9


def test_estimate_bpm():
    # hits laid exactly on a 125 BPM eighth-note grid (step 0.24s)
    step = (60.0 / 125) / 2
    seq = Sequence(
        events=[Event(step * i, 0, 100) for i in range(6)], duration=step * 6, bpm=100
    )
    assert abs(estimate_bpm(seq, subdivisions=2) - 125) < 2
    # too few hits -> keeps current bpm
    short = Sequence(events=[Event(0.0, 0, 100), Event(0.3, 1, 100)], duration=1.0, bpm=140)
    assert estimate_bpm(short) == 140


def test_quantize_loop_grid_unit():
    # a finer grid trims the tail tighter than a bar grid
    seq = Sequence(events=[Event(0.0, 0, 100), Event(2.6, 1, 100)], duration=4.0, bpm=120)
    quantize_loop(seq, grid_beats=1)  # snap to beats -> 2.5s
    assert seq.duration == 2.5
    seq2 = Sequence(events=[Event(0.0, 0, 100), Event(2.6, 1, 100)], duration=4.0, bpm=120)
    quantize_loop(seq2, grid_beats=4)  # snap to bars -> 4.0s
    assert seq2.duration == 4.0


def test_recorder():
    rec = Recorder()
    assert not rec.active
    rec.start()
    assert rec.active
    rec.record(0, 100)
    time.sleep(0.02)
    rec.record(3, 90)
    seq = rec.stop()
    assert not rec.active
    assert len(seq.events) == 2
    assert seq.events[0].pad == 0 and seq.events[1].pad == 3
    assert seq.events[0].t == 0.0  # first hit anchors t=0
    assert seq.events[1].t > seq.events[0].t
    assert seq.duration >= seq.events[1].t


def test_recorder_arms_on_first_hit():
    rec = Recorder()
    rec.start()
    assert rec.active and rec.waiting  # armed, waiting for the first hit
    time.sleep(0.05)  # delay before first hit must NOT become leading silence
    rec.record(2, 100)
    assert not rec.waiting
    time.sleep(0.02)
    rec.record(4, 90)
    seq = rec.stop()
    assert seq.events[0].t == 0.0
    assert seq.events[1].t < 0.05  # only the gap between hits, not the arm delay


def test_recorder_armed_no_hit():
    rec = Recorder()
    rec.start()
    seq = rec.stop()  # never hit -> empty take
    assert seq is not None and seq.events == []


def test_store_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        store = SequenceStore(directory=tmp)
        seq = Sequence(events=[Event(0.0, 1, 100)], duration=0.5)
        name = store.save(seq)
        assert name == "seq_001.json"
        name2 = store.save(Sequence(events=[], duration=0.1))
        assert name2 == "seq_002.json"  # auto-increments
        loaded = store.load(name)
        assert loaded.events[0].pad == 1
        assert loaded.name == "seq_001"


def test_player_once():
    fired = []
    seq = Sequence(events=[Event(0.0, 0, 100), Event(0.02, 5, 80)], duration=0.04)
    player = SequencePlayer(seq, on_event=lambda p, v: fired.append((p, v)), loop=False)
    player.start()
    time.sleep(0.2)
    assert player.playing is False
    assert fired == [(0, 100), (5, 80)]


def test_player_loop():
    fired = []
    seq = Sequence(events=[Event(0.0, 2, 90)], duration=0.03)
    player = SequencePlayer(seq, on_event=lambda p, v: fired.append((p, v)), loop=True)
    player.start()
    time.sleep(0.15)
    player.stop()
    assert player.playing is False
    assert len(fired) >= 2  # looped several times


def test_bank_roundtrip():
    with tempfile.TemporaryDirectory() as tmp:
        store = BankStore(directory=tmp)
        bank = Bank(name="Bank-A")
        bank.pads[1] = "seq_001.json"
        bank.pads[7] = "seq_002.json"
        store.save(bank)
        loaded = store.load("Bank-A")
        assert loaded.pads[1] == "seq_001.json"
        assert loaded.pads[7] == "seq_002.json"
        assert loaded.pads[0] is None


def test_active_bank():
    with tempfile.TemporaryDirectory() as tmp:
        store = BankStore(directory=tmp)
        assert store.get_active_name() == config.DEFAULT_BANK  # default when unset
        store.set_active_name("Bank-B")
        assert store.get_active_name() == "Bank-B"


def _run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in tests:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"PASSED {len(tests)} tests")


if __name__ == "__main__":
    _run_all()
