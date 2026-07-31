"""Generate a default drum kit of 8 synthesized WAV samples.

This lets the octapad make sound out of the box without sourcing WAV files.
Run it with::

    python tools/generate_sounds.py            # writes sounds/kit01/pad1..8.wav
    python tools/generate_sounds.py my_kit     # writes sounds/my_kit/...

Replace any padN.wav with your own recording to customize a kit.
"""

import os
import sys
import wave

import numpy as np

SR = 44100


def _write_wav(path, samples):
    """Write a mono 16-bit WAV from a float array in the range [-1, 1]."""
    samples = np.clip(samples, -1.0, 1.0)
    data = (samples * 32767).astype("<i2")
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


def _t(duration):
    return np.linspace(0.0, duration, int(SR * duration), endpoint=False)


def kick(duration=0.35, pitch=1.0):
    t = _t(duration)
    freq = (45.0 + 90.0 * np.exp(-t * 30.0)) * pitch
    phase = 2 * np.pi * np.cumsum(freq) / SR
    return np.sin(phase) * np.exp(-t * 9.0)


def snare(duration=0.25, pitch=1.0):
    t = _t(duration)
    tone = np.sin(2 * np.pi * 180.0 * pitch * t) * np.exp(-t * 22.0)
    noise = np.random.uniform(-1, 1, len(t)) * np.exp(-t * 18.0)
    return 0.4 * tone + 0.7 * noise


def hat(duration, decay):
    t = _t(duration)
    noise = np.random.uniform(-1, 1, len(t))
    # crude high-pass via first difference -> bright, metallic
    hp = np.diff(noise, prepend=0.0)
    return hp * np.exp(-t * decay)


def tom(freq, duration=0.3):
    t = _t(duration)
    return np.sin(2 * np.pi * freq * t) * np.exp(-t * 10.0)


def clap(duration=0.3):
    t = _t(duration)
    out = np.zeros(len(t))
    for offset in (0.0, 0.01, 0.02, 0.03):
        start = int(offset * SR)
        env = np.exp(-np.maximum(t - offset, 0) * 40.0)
        out += np.roll(np.random.uniform(-1, 1, len(t)) * env, start) if start else (
            np.random.uniform(-1, 1, len(t)) * env
        )
    return out * 0.6


def crash(duration=1.4):
    t = _t(duration)
    noise = np.random.uniform(-1, 1, len(t))
    hp = np.diff(noise, prepend=0.0)
    shimmer = 1.0 + 0.2 * np.sin(2 * np.pi * 30.0 * t)
    return hp * np.exp(-t * 3.0) * shimmer


def build_kit(pitch=1.0):
    """Return the 8 pad samples in order (kick, snare, hats, toms, clap, crash)."""
    return [
        kick(pitch=pitch),
        snare(pitch=pitch),
        hat(0.08, decay=60.0),   # closed hat
        hat(0.35, decay=12.0),   # open hat
        tom(110.0 * pitch),      # low tom
        tom(165.0 * pitch),      # mid tom
        clap(),
        crash(),
    ]


def main(kit_name="kit01", pitch=1.0):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out_dir = os.path.join(root, "sounds", kit_name)
    os.makedirs(out_dir, exist_ok=True)
    for i, samples in enumerate(build_kit(pitch), start=1):
        # normalize to avoid clipping while keeping punch
        peak = np.max(np.abs(samples)) or 1.0
        samples = samples / peak * 0.9
        path = os.path.join(out_dir, f"pad{i}.wav")
        _write_wav(path, samples)
        print(f"wrote {path}")


if __name__ == "__main__":
    name = sys.argv[1] if len(sys.argv) > 1 else "kit01"
    factor = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    main(name, factor)
