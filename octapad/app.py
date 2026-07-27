"""The Octapad application: a small pygame window that shows the 8 pads,
plays sounds on hit, and works in either live (serial) or mock (keyboard) mode.
"""

import pygame

from . import config
from .audio import AudioEngine
from .inputs import SerialInput
from .midi import MidiOutput

# --- Window / layout constants -------------------------------------------
PAD_W, PAD_H = 110, 110
PAD_GAP = 16
MARGIN = 24
COLS, ROWS = 4, 2
WIN_W = MARGIN * 2 + COLS * PAD_W + (COLS - 1) * PAD_GAP
WIN_H = MARGIN * 2 + 40 + ROWS * PAD_H + (ROWS - 1) * PAD_GAP

BG_COLOR = (24, 26, 32)
PAD_COLOR = (52, 56, 70)
PAD_HIT_COLOR = (90, 200, 255)
TEXT_COLOR = (230, 230, 235)
SUBTEXT_COLOR = (150, 154, 165)

# How fast a pad's flash fades back to rest (per frame, 0..1 of brightness).
FLASH_DECAY = 0.12


class OctapadApp:
    def __init__(
        self,
        mode="mock",
        port=None,
        kit=config.DEFAULT_KIT,
        midi_port=config.DEFAULT_MIDI_PORT,
        midi_virtual=True,
    ):
        self.mode = mode
        self.port = port
        # Output is either local audio (mock/live) or MIDI to a DAW (midi mode).
        if mode == "midi":
            self.output = MidiOutput(port_name=midi_port, virtual=midi_virtual)
        else:
            self.output = AudioEngine(kit)
        # Per-pad flash brightness (0 = rest, 1 = fully lit) for visual feedback.
        self._flash = [0.0] * config.NUM_PADS
        self._serial = None
        self._running = False

        pygame.display.set_caption(f"Octapad - {mode} mode")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        self.font = pygame.font.SysFont("Arial", 20, bold=True)
        self.small_font = pygame.font.SysFont("Arial", 14)

    # --- hit handling -----------------------------------------------------
    def on_hit(self, pad, velocity=config.MOCK_VELOCITY):
        """Trigger a pad: play its sound and light it up."""
        if not 0 <= pad < config.NUM_PADS:
            return
        self.output.play(pad, velocity)
        self._flash[pad] = 1.0

    # --- main loop --------------------------------------------------------
    def run(self):
        # Both live and midi modes read hits from the hardware over serial.
        # A port is optional in midi mode so you can test routing via keyboard.
        if self.mode in ("live", "midi") and self.port:
            self._start_serial()

        self._running = True
        clock = pygame.time.Clock()
        while self._running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self._running = False
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        self._running = False
                    elif event.key in config.KEY_MAP:
                        # Keyboard works in both modes (handy for testing live).
                        self.on_hit(config.KEY_MAP[event.key], config.MOCK_VELOCITY)

            self._draw()
            pygame.display.flip()
            clock.tick(60)

        self._shutdown()

    def _start_serial(self):
        try:
            self._serial = SerialInput(self.port, self.on_hit)
            self._serial.start()
            print(f"[live] listening on {self.port} @ {config.SERIAL_BAUD} baud")
        except Exception as exc:  # noqa: BLE001 - report and fall back to keyboard
            print(f"[live] could not open serial port {self.port!r}: {exc}")
            print("[live] continuing with keyboard input only.")

    def _shutdown(self):
        if self._serial is not None:
            self._serial.stop()
        self.output.close()
        pygame.quit()

    # --- drawing ----------------------------------------------------------
    def _draw(self):
        self.screen.fill(BG_COLOR)
        title = self.font.render(
            f"OCTAPAD  |  {self.mode.upper()} MODE  |  {self.output.description}",
            True,
            TEXT_COLOR,
        )
        self.screen.blit(title, (MARGIN, MARGIN // 2))

        for pad in range(config.NUM_PADS):
            col = pad % COLS
            row = pad // COLS
            x = MARGIN + col * (PAD_W + PAD_GAP)
            y = MARGIN + 40 + row * (PAD_H + PAD_GAP)

            b = self._flash[pad]
            color = _lerp(PAD_COLOR, PAD_HIT_COLOR, b)
            pygame.draw.rect(self.screen, color, (x, y, PAD_W, PAD_H), border_radius=12)

            key = config.PAD_KEYS[pad]
            label = config.PAD_LABELS[pad]
            key_surf = self.font.render(key, True, TEXT_COLOR)
            label_surf = self.small_font.render(label, True, SUBTEXT_COLOR)
            if self.mode == "midi":
                info = f"note {config.MIDI_NOTES[pad]}"
            else:
                info = f"pad {pad + 1}"
            num_surf = self.small_font.render(info, True, SUBTEXT_COLOR)
            self.screen.blit(key_surf, (x + 12, y + 10))
            self.screen.blit(label_surf, (x + 12, y + PAD_H - 42))
            self.screen.blit(num_surf, (x + 12, y + PAD_H - 24))

            # Fade the flash for next frame.
            if b > 0:
                self._flash[pad] = max(0.0, b - FLASH_DECAY)


def _lerp(c0, c1, t):
    """Linear interpolation between two RGB colors, t in 0..1."""
    return tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))
