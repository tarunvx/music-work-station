"""Fix and musically tighten already-recorded sequence files.

By default it trims leading silence so every sequence starts on its first hit
(t=0). It can also snap each hit to a musical grid (quantize timing), estimate
the tempo, and snap the loop length.

Examples::

    python tools/fix_sequences.py --dry-run              # preview head-trim on all
    python tools/fix_sequences.py                         # trim heads of all seqs
    python tools/fix_sequences.py --notes 1/16            # quantize hits to 16ths
    python tools/fix_sequences.py --notes 1/8 --strength 0.8   # 80% toward 8ths
    python tools/fix_sequences.py --notes 1/16 --auto-bpm      # estimate tempo first
    python tools/fix_sequences.py --notes 1/16 --grid 4        # also snap tail to 1 bar
    python tools/fix_sequences.py seq_001.json --notes 1/8 --verbose
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from octapad.sequencer import (
    SequenceStore,
    estimate_bpm,
    quantize_events,
    quantize_loop,
    trim_head,
)

# Friendly note value -> grid steps per beat.
NOTE_SUBDIVISIONS = {
    "1/4": 1,
    "1/8": 2,
    "1/16": 4,
    "1/32": 8,
    "1/8t": 3,
    "1/16t": 6,
}


def parse_notes(value):
    if value is None:
        return None
    key = value.strip().lower()
    if key in NOTE_SUBDIVISIONS:
        return NOTE_SUBDIVISIONS[key]
    try:
        return float(value)  # raw steps-per-beat
    except ValueError:
        raise SystemExit(
            f"bad --notes value {value!r}; use one of "
            f"{', '.join(NOTE_SUBDIVISIONS)} or a number of steps per beat"
        )


def _summary(seq):
    first = round(seq.events[0].t, 3) if seq.events else None
    last = round(seq.events[-1].t, 3) if seq.events else None
    return f"bpm={round(seq.bpm, 1)} first={first} last={last} dur={round(seq.duration, 3)}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fix and tighten saved sequences.")
    parser.add_argument("names", nargs="*", help="sequence files (default: all)")
    parser.add_argument(
        "--notes",
        default=None,
        help="quantize each hit to this grid: 1/4,1/8,1/16,1/32,1/8T,1/16T (or steps/beat)",
    )
    parser.add_argument("--strength", type=float, default=1.0, help="0..1 quantize strength")
    parser.add_argument("--auto-bpm", action="store_true", help="estimate tempo from the hits")
    parser.add_argument(
        "--grid",
        type=float,
        default=None,
        help="also snap the loop length to this grid in beats (4=bar, 2=half)",
    )
    parser.add_argument("--bpm", type=float, default=None, help="override tempo before quantizing")
    parser.add_argument("--dry-run", action="store_true", help="preview only, don't write")
    parser.add_argument("--verbose", action="store_true", help="print each hit before/after")
    args = parser.parse_args(argv)

    subdivisions = parse_notes(args.notes)
    store = SequenceStore()
    names = args.names or sorted(f for f in os.listdir(store.directory) if f.endswith(".json"))
    if not names:
        print("no sequences found in", store.directory)
        return 1

    changed = 0
    for name in names:
        try:
            seq = store.load(name)
        except (OSError, ValueError) as exc:
            print(f"skip {name}: {exc}")
            continue

        before = _summary(seq)
        old_ts = [e.t for e in seq.events]

        if args.bpm:
            seq.bpm = args.bpm
        if args.auto_bpm:
            seq.bpm = estimate_bpm(seq, int(subdivisions or 4))
        trim_head(seq)
        if subdivisions:
            quantize_events(seq, subdivisions, args.strength)
        if args.grid is not None:
            quantize_loop(seq, args.grid)

        after = _summary(seq)
        if before == after and [e.t for e in seq.events] == old_ts:
            print(f"  =  {name}: {after}")
            continue
        changed += 1
        print(f"  ~  {name}: {before}  ->  {after}")
        if args.verbose:
            for old, ev in zip(old_ts, seq.events):
                mark = "" if abs(old - ev.t) < 1e-6 else "  <-- moved"
                print(f"       pad {ev.pad}: {round(old, 3)} -> {round(ev.t, 3)}{mark}")
        if not args.dry_run:
            store.save(seq, name)

    verb = "would change" if args.dry_run else "changed"
    print(f"{verb} {changed} of {len(names)} sequence(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
