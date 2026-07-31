"""The Octapad application: a pygame window showing the 8 pads.

It plays hits through the active output (local audio or MIDI) and hosts the
sequencer: record a loop with a countdown, audition it, then assign it to a pad
in the active bank. In Launch mode, mapped pads toggle their sequence loop.

Input comes from the keyboard (always) and/or the hardware over serial.
"""

import time

import pygame

from . import config
from .audio import AudioEngine, list_kits
from .banks import BankStore
from .inputs import SerialInput
from .midi import MidiOutput
from .sequencer import Recorder, SequencePlayer, SequenceStore, apply_bpm, quantize_loop

# --- Window / layout constants -------------------------------------------
PAD_W, PAD_H = 110, 110
PAD_GAP = 16
MARGIN = 24
COLS, ROWS = 4, 2
STATUS_H = 70
WIN_W = MARGIN * 2 + COLS * PAD_W + (COLS - 1) * PAD_GAP
WIN_H = MARGIN * 2 + 40 + ROWS * PAD_H + (ROWS - 1) * PAD_GAP + STATUS_H

BG_COLOR = (24, 26, 32)
PAD_COLOR = (52, 56, 70)
PAD_HIT_COLOR = (90, 200, 255)
TEXT_COLOR = (230, 230, 235)
SUBTEXT_COLOR = (150, 154, 165)
REC_COLOR = (235, 80, 80)
LOOP_COLOR = (90, 210, 130)
TAG_COLOR = (120, 124, 140)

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
        bank=None,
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

        # --- sequencer state ---
        self.seq_store = SequenceStore()
        self.bank_store = BankStore()
        bank_name = bank or self.bank_store.get_active_name()
        self.bank = self.bank_store.load(bank_name)
        self.bank_store.set_active_name(self.bank.name)
        # pad -> loaded Sequence (from the bank) or None
        self.bank_sequences = self._load_bank_sequences()

        self.recorder = Recorder()
        self.pending = None  # unsaved take, held after recording
        self.audition = None  # SequencePlayer for p/l on the pending take
        self.launch_players = {}  # pad -> SequencePlayer for looping clips
        self.launch_mode = False
        self.assign_mode = False
        self._countdown_left = 0  # counts remaining before recording starts
        self._countdown_next = 0.0  # perf_counter time of next count tick
        self._countdown_interval = 0.0
        self.bpm = config.DEFAULT_BPM
        self.quant_options = config.QUANT_GRID_OPTIONS
        self._quant_index = (
            self.quant_options.index(config.BEATS_PER_BAR)
            if config.BEATS_PER_BAR in self.quant_options
            else 0
        )
        self.quant_beats = self.quant_options[self._quant_index]
        self.quantize_enabled = config.QUANTIZE_LOOP
        self.countdown_enabled = config.COUNTDOWN_ENABLED
        self.selected_pad = None  # tempo-edit target in Launch mode
        self.kits = list_kits()
        self.kit_index = self._current_kit_index()

        pygame.display.set_caption(f"Octapad - {mode} mode")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        self.font = pygame.font.SysFont("Arial", 20, bold=True)
        self.small_font = pygame.font.SysFont("Arial", 14)
        self.big_font = pygame.font.SysFont("Arial", 96, bold=True)
        self._build_pad_surfaces()

    def _load_bank_sequences(self):
        seqs = {i: None for i in range(config.NUM_PADS)}
        for pad, filename in self.bank.pads.items():
            if not filename:
                continue
            try:
                seqs[pad] = self.seq_store.load(filename)
            except (OSError, ValueError) as exc:
                print(f"[bank] could not load {filename} for pad {pad + 1}: {exc}")
        return seqs

    def _current_kit_index(self):
        name = getattr(self.output, "kit_name", None)
        return self.kits.index(name) if name in self.kits else 0

    def _build_pad_surfaces(self):
        """Pre-render static pad text once so the frame loop only blits."""
        self._pad_surf = []
        for pad in range(config.NUM_PADS):
            key = self.font.render(config.PAD_KEYS[pad], True, TEXT_COLOR)
            label = self.small_font.render(config.PAD_LABELS[pad], True, SUBTEXT_COLOR)
            info_text = (
                f"note {config.MIDI_NOTES[pad]}" if self.mode == "midi" else f"pad {pad + 1}"
            )
            info = self.small_font.render(info_text, True, SUBTEXT_COLOR)
            self._pad_surf.append((key, label, info))
        self._tag_seq = self.small_font.render("\u266a seq", True, TAG_COLOR)
        self._tag_loop = self.small_font.render("\u25b6 loop", True, LOOP_COLOR)

    # --- output ----------------------------------------------------------
    def _trigger(self, pad, velocity):
        """Play a pad through the active output and light it up."""
        if not 0 <= pad < config.NUM_PADS:
            return
        self.output.play(pad, velocity)
        self._flash[pad] = 1.0

    # --- hit handling -----------------------------------------------------
    def on_hit(self, pad, velocity=config.MOCK_VELOCITY):
        """Handle a pad press from the keyboard or hardware."""
        if not 0 <= pad < config.NUM_PADS:
            return
        if self.assign_mode:
            self._assign_pending_to(pad)
            return
        if self.recorder.active:
            self.recorder.record(pad, velocity)
            self._trigger(pad, velocity)
            return
        if self.launch_mode and self.bank_sequences[pad] is not None:
            self._toggle_launch(pad)
            return
        self._trigger(pad, velocity)

    # --- control handling -------------------------------------------------
    def on_control(self, action):
        """Handle a control button from the keyboard or hardware."""
        if action == config.ACTION_RECORD:
            self._start_countdown()
        elif action == config.ACTION_STOP:
            self._stop()
        elif action == config.ACTION_PLAY:
            self._audition(loop=False)
        elif action == config.ACTION_LOOP:
            self._audition(loop=True)
        elif action == config.ACTION_ASSIGN:
            if self.pending is not None:
                self.assign_mode = True
        elif action == config.ACTION_DELETE:
            self._discard_pending()
        elif action == config.ACTION_MODE:
            self.launch_mode = not self.launch_mode
        elif action == config.ACTION_TEMPO_UP:
            self._adjust_tempo(config.BPM_STEP)
        elif action == config.ACTION_TEMPO_DOWN:
            self._adjust_tempo(-config.BPM_STEP)
        elif action == config.ACTION_KIT_PREV:
            self._switch_kit(-1)
        elif action == config.ACTION_KIT_NEXT:
            self._switch_kit(1)
        elif action == config.ACTION_QUANT_CYCLE:
            self._cycle_quant()
        elif action == config.ACTION_QUANT_TOGGLE:
            self._toggle_quant()
        elif action == config.ACTION_COUNTDOWN_TOGGLE:
            self.countdown_enabled = not self.countdown_enabled

    # --- recording --------------------------------------------------------
    def _start_countdown(self):
        if self.recorder.active or self._countdown_left > 0:
            return
        self._discard_pending()  # a new take replaces any un-assigned one
        if not self.countdown_enabled:
            self.recorder.start()  # record immediately, no lead-in
            return
        self._countdown_interval = 60.0 / self.bpm
        self._countdown_left = config.COUNTDOWN_BEATS
        self._countdown_next = time.perf_counter() + self._countdown_interval

    def _tick_countdown(self):
        if self._countdown_left <= 0:
            return
        if time.perf_counter() >= self._countdown_next:
            self._countdown_left -= 1
            if self._countdown_left <= 0:
                self.recorder.start()
            else:
                self._countdown_next += self._countdown_interval

    def _stop(self):
        self.assign_mode = False
        self._countdown_left = 0
        if self.recorder.active:
            self.pending = self.recorder.stop()
            if self.pending is not None:
                if not self.pending.events:  # armed but never hit -> nothing to keep
                    self.pending = None
                else:
                    self.pending.bpm = self.bpm
                    if self.quantize_enabled:
                        quantize_loop(self.pending, self.quant_beats)
        self._stop_audition()
        self._stop_all_launch()

    def _stop_all_launch(self):
        for player in self.launch_players.values():
            player.stop()
        self.launch_players.clear()

    # --- audition (p / l on the pending take) ----------------------------
    def _audition(self, loop):
        if self.pending is None:
            return
        # Toggle off if the loop key is pressed while already looping.
        if loop and self.audition is not None and self.audition.playing and self.audition.loop:
            self._stop_audition()
            return
        self._stop_audition()
        self.audition = SequencePlayer(self.pending, on_event=self._trigger, loop=loop)
        self.audition.start()

    def _stop_audition(self):
        if self.audition is not None:
            self.audition.stop()
            self.audition = None

    def _discard_pending(self):
        self._stop_audition()
        self.assign_mode = False
        self.pending = None

    # --- assigning to a bank pad -----------------------------------------
    def _assign_pending_to(self, pad):
        filename = self.seq_store.save(self.pending)
        self.bank.pads[pad] = filename
        self.bank_store.save(self.bank)
        self.bank_sequences[pad] = self.pending
        print(f"[bank] {self.bank.name}: pad {pad + 1} <- {filename}")
        self._stop_audition()
        self.pending = None
        self.assign_mode = False

    # --- launch mode (clip loops) ----------------------------------------
    def _toggle_launch(self, pad):
        # Selecting a pad makes its sequence the tempo-edit target.
        self.selected_pad = pad
        self.bpm = int(round(self.bank_sequences[pad].bpm))
        player = self.launch_players.get(pad)
        if player is not None and player.playing:
            player.stop()
            del self.launch_players[pad]
            return
        player = SequencePlayer(self.bank_sequences[pad], on_event=self._trigger, loop=True)
        player.start()
        self.launch_players[pad] = player

    # --- tempo -----------------------------------------------------------
    def _tempo_target(self):
        """Return (sequence, filename_or_None, player_or_None) for tempo edits."""
        # In Launch mode the selected pad's loop is the target, even if a
        # not-yet-assigned take is still pending.
        if self.launch_mode and self.selected_pad is not None:
            seq = self.bank_sequences[self.selected_pad]
            if seq is not None:
                filename = self.bank.pads[self.selected_pad]
                return seq, filename, self.launch_players.get(self.selected_pad)
        if self.pending is not None:
            return self.pending, None, self.audition
        return None, None, None

    def _adjust_tempo(self, delta):
        self.bpm = max(config.BPM_MIN, min(config.BPM_MAX, self.bpm + delta))
        self._update_target(lambda seq: apply_bpm(seq, self.bpm))

    def _cycle_quant(self):
        self._quant_index = (self._quant_index + 1) % len(self.quant_options)
        self.quant_beats = self.quant_options[self._quant_index]
        if self.quantize_enabled:
            self._update_target(lambda seq: quantize_loop(seq, self.quant_beats))

    def _toggle_quant(self):
        self.quantize_enabled = not self.quantize_enabled
        if self.quantize_enabled:  # apply immediately to the current target
            self._update_target(lambda seq: quantize_loop(seq, self.quant_beats))

    def _update_target(self, mutate):
        """Apply an in-place edit to the current tempo/quantize target, saving and
        relaunching it (race-free) if it is a saved and/or playing sequence."""
        target, filename, player = self._tempo_target()
        if target is None:
            return
        was_playing = player is not None and player.playing
        loop = player.loop if player is not None else False
        if was_playing:
            player.stop()
        mutate(target)
        if filename is not None:
            self.seq_store.save(target, filename)
        if was_playing:
            fresh = SequencePlayer(target, on_event=self._trigger, loop=loop)
            fresh.start()
            if player is self.audition:
                self.audition = fresh
            elif self.selected_pad is not None:
                self.launch_players[self.selected_pad] = fresh

    # --- kit switching ---------------------------------------------------
    def _switch_kit(self, delta):
        if not hasattr(self.output, "load_kit") or len(self.kits) <= 1:
            return
        self.kit_index = (self.kit_index + delta) % len(self.kits)
        self.output.load_kit(self.kits[self.kit_index])

    def _grid_label(self):
        return {1: "1/4 bar", 2: "1/2 bar", 4: "1 bar", 8: "2 bars"}.get(
            self.quant_beats, f"{self.quant_beats} beats"
        )

    # --- main loop --------------------------------------------------------
    def run(self):
        # Both live and midi modes read from the hardware over serial.
        # A port is optional so you can drive everything from the keyboard.
        if self.mode in ("live", "midi") and self.port:
            self._start_serial()

        self._running = True
        clock = pygame.time.Clock()
        while self._running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self._running = False
                elif event.type == pygame.KEYDOWN:
                    self._handle_key(event.key)

            self._tick_countdown()
            self._draw()
            pygame.display.flip()
            clock.tick(60)

        self._shutdown()

    def _handle_key(self, key):
        if key == pygame.K_ESCAPE:
            self._running = False
        elif key in config.CONTROL_KEY_MAP:
            self.on_control(config.CONTROL_KEY_MAP[key])
        elif key in config.KEY_MAP:
            self.on_hit(config.KEY_MAP[key], config.MOCK_VELOCITY)

    def _start_serial(self):
        try:
            self._serial = SerialInput(self.port, self.on_hit, self.on_control)
            self._serial.start()
            print(f"[serial] listening on {self.port} @ {config.SERIAL_BAUD} baud")
        except Exception as exc:  # noqa: BLE001 - report and fall back to keyboard
            print(f"[serial] could not open port {self.port!r}: {exc}")
            print("[serial] continuing with keyboard input only.")

    def _shutdown(self):
        self._stop_audition()
        self._stop_all_launch()
        if self._serial is not None:
            self._serial.stop()
        self.output.close()
        pygame.quit()

    # --- drawing ----------------------------------------------------------
    def _draw(self):
        self.screen.fill(BG_COLOR)
        mode_tag = "LAUNCH" if self.launch_mode else "INSTRUMENT"
        title = self.font.render(
            f"OCTAPAD  |  {self.mode.upper()}  |  {mode_tag}  |  {self.bank.name}  |  {self.bpm} BPM",
            True,
            TEXT_COLOR,
        )
        self.screen.blit(title, (MARGIN, MARGIN // 2))

        for pad in range(config.NUM_PADS):
            self._draw_pad(pad)

        self._draw_status()
        self._draw_countdown()

    def _draw_pad(self, pad):
        col = pad % COLS
        row = pad // COLS
        x = MARGIN + col * (PAD_W + PAD_GAP)
        y = MARGIN + 40 + row * (PAD_H + PAD_GAP)

        b = self._flash[pad]
        color = _lerp(PAD_COLOR, PAD_HIT_COLOR, b)
        pygame.draw.rect(self.screen, color, (x, y, PAD_W, PAD_H), border_radius=12)

        # Highlight a pad that is currently launching a loop.
        launching = pad in self.launch_players and self.launch_players[pad].playing
        if launching:
            pygame.draw.rect(
                self.screen, LOOP_COLOR, (x, y, PAD_W, PAD_H), width=3, border_radius=12
            )
        elif self.launch_mode and pad == self.selected_pad:
            pygame.draw.rect(
                self.screen, TEXT_COLOR, (x, y, PAD_W, PAD_H), width=1, border_radius=12
            )

        key_surf, label_surf, info_surf = self._pad_surf[pad]
        self.screen.blit(key_surf, (x + 12, y + 8))

        # Sequence tag (if this pad has a mapped sequence in the bank).
        if self.bank_sequences[pad] is not None:
            self.screen.blit(self._tag_loop if launching else self._tag_seq, (x + 12, y + 40))

        self.screen.blit(label_surf, (x + 12, y + PAD_H - 42))
        self.screen.blit(info_surf, (x + 12, y + PAD_H - 24))

        if b > 0:
            self._flash[pad] = max(0.0, b - FLASH_DECAY)

    def _draw_status(self):
        y = WIN_H - STATUS_H + 8
        if self.recorder.active:
            if self.recorder.waiting:
                text, color = "\u25cb ARMED  -  hit a pad to start recording", REC_COLOR
            else:
                text, color = "\u25cf RECORDING  -  press E to stop", REC_COLOR
        elif self.assign_mode:
            text, color = "ASSIGN: press a pad key to save this sequence to it", LOOP_COLOR
        elif self.pending is not None:
            n = len(self.pending.events)
            d = self.pending.duration
            text = f"PENDING: {n} hits, {d:.1f}s, {int(self.pending.bpm)} BPM  -  P:play  L:loop  B+pad:save  Del:discard"
            color = TEXT_COLOR
        else:
            text = "R:rec  Tab:mode  Q:grid  W:quant  N:count-in  \u25b2\u25bc:tempo  \u25c0\u25b6:kit"
            color = SUBTEXT_COLOR
        self.screen.blit(self.small_font.render(text, True, color), (MARGIN, y))
        quant = f"grid {self._grid_label()}" if self.quantize_enabled else "grid OFF"
        countin = "count-in ON" if self.countdown_enabled else "count-in OFF"
        info2 = f"{self.output.description}   |   {quant}   |   {countin}"
        self.screen.blit(self.small_font.render(info2, True, SUBTEXT_COLOR), (MARGIN, y + 22))

    def _draw_countdown(self):
        if self._countdown_left <= 0:
            return
        num = self.big_font.render(str(self._countdown_left), True, REC_COLOR)
        rect = num.get_rect(center=(WIN_W // 2, MARGIN + 40 + PAD_H + PAD_GAP // 2))
        self.screen.blit(num, rect)


def _lerp(c0, c1, t):
    """Linear interpolation between two RGB colors, t in 0..1."""
    return tuple(int(a + (b - a) * t) for a, b in zip(c0, c1))
