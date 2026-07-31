"""Audio playback engine built on pygame.mixer.

Samples are decoded into memory once at load time, so triggering a pad never
touches the disk. Velocity scales the playback volume.
"""

import os

import pygame

from . import config


def list_kits():
    """Return sorted kit folder names under the sounds directory."""
    if not os.path.isdir(config.SOUNDS_DIR):
        return []
    kits = []
    for name in sorted(os.listdir(config.SOUNDS_DIR)):
        path = os.path.join(config.SOUNDS_DIR, name)
        if os.path.isdir(path) and os.path.exists(os.path.join(path, "pad1.wav")):
            kits.append(name)
    return kits


class AudioEngine:
    """Loads a kit of WAV samples and plays them with velocity-scaled volume."""

    def __init__(self, kit_name=config.DEFAULT_KIT):
        pygame.mixer.set_num_channels(config.MIXER_CHANNELS)
        self.kit_name = None
        self.sounds = [None] * config.NUM_PADS
        self.load_kit(kit_name)

    def load_kit(self, kit_name):
        """Load (or reload) all 8 samples for the given kit folder."""
        kit_dir = os.path.join(config.SOUNDS_DIR, kit_name)
        sounds = []
        for i in range(1, config.NUM_PADS + 1):
            path = os.path.join(kit_dir, f"pad{i}.wav")
            if os.path.exists(path):
                sounds.append(pygame.mixer.Sound(path))
            else:
                print(f"[audio] warning: missing sample {path}")
                sounds.append(None)
        self.sounds = sounds
        self.kit_name = kit_name
        self.description = f"local audio (kit: {kit_name})"

    def play(self, pad, velocity=config.MAX_VELOCITY):
        """Play the sample mapped to ``pad`` (0-based) at the given velocity."""
        if not 0 <= pad < len(self.sounds):
            return
        sound = self.sounds[pad]
        if sound is None:
            return
        channel = sound.play()
        if channel is not None:
            gain = velocity / config.MAX_VELOCITY
            channel.set_volume(max(0.0, min(1.0, gain)))

    def close(self):
        """Stop any playing sounds. Kept for a common output interface."""
        pygame.mixer.stop()
