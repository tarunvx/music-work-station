"""Command-line entry point.

Usage::

    python -m octapad --mode mock          # play with the keyboard (A S D F Z X C V)
    python -m octapad --mode live --port /dev/tty.usbserial   # read from hardware
"""

import argparse

import pygame

from . import config


def build_parser():
    parser = argparse.ArgumentParser(prog="octapad", description="8-pad drum trigger.")
    parser.add_argument(
        "--mode",
        choices=["mock", "live", "midi"],
        default="mock",
        help=(
            "mock = keyboard -> audio, live = serial -> audio, "
            "midi = serial -> MIDI to a DAW (default: mock)"
        ),
    )
    parser.add_argument(
        "--port",
        default=None,
        help="serial port for live/midi mode (e.g. /dev/tty.usbserial or COM3)",
    )
    parser.add_argument(
        "--kit",
        default=config.DEFAULT_KIT,
        help=f"sound kit folder under sounds/ (default: {config.DEFAULT_KIT})",
    )
    parser.add_argument(
        "--midi-port",
        default=config.DEFAULT_MIDI_PORT,
        help=(
            "MIDI port name for midi mode. With --no-virtual-midi this must be an "
            f"existing port; otherwise a virtual one is created (default: "
            f"{config.DEFAULT_MIDI_PORT})"
        ),
    )
    parser.add_argument(
        "--no-virtual-midi",
        action="store_true",
        help="connect to an existing MIDI port instead of creating a virtual one "
        "(required on Windows; use with a loopMIDI port)",
    )
    parser.add_argument(
        "--list-midi-ports",
        action="store_true",
        help="list available MIDI output ports and exit",
    )
    parser.add_argument(
        "--bank",
        default=None,
        help="bank to load at startup (default: last active bank, else Bank-A)",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

    if args.list_midi_ports:
        from .midi import list_output_ports

        ports = list_output_ports()
        print("Available MIDI output ports:")
        for name in ports:
            print(f"  - {name}")
        if not ports:
            print("  (none)")
        return 0

    if args.mode == "live" and not args.port:
        print("live mode needs a serial port. Example:")
        print("  python -m octapad --mode live --port /dev/tty.usbserial")
        print(f"  (common ports: {', '.join(config.DEFAULT_PORT_HINTS)})")
        return 2

    # pygame.init pulls in the mixer; pre_init tunes latency before it starts.
    pygame.mixer.pre_init(
        frequency=config.AUDIO_FREQUENCY,
        size=-16,
        channels=2,
        buffer=config.AUDIO_BUFFER,
    )
    pygame.init()

    # Imported here so pygame is initialized before the app builds fonts/mixer.
    from .app import OctapadApp

    app = OctapadApp(
        mode=args.mode,
        port=args.port,
        kit=args.kit,
        midi_port=args.midi_port,
        midi_virtual=not args.no_virtual_midi,
        bank=args.bank,
    )
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
