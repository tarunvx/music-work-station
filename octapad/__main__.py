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
        choices=["mock", "live"],
        default="mock",
        help="mock = keyboard input, live = Arduino over serial (default: mock)",
    )
    parser.add_argument(
        "--port",
        default=None,
        help="serial port for live mode (e.g. /dev/tty.usbserial or COM3)",
    )
    parser.add_argument(
        "--kit",
        default=config.DEFAULT_KIT,
        help=f"sound kit folder under sounds/ (default: {config.DEFAULT_KIT})",
    )
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)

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

    app = OctapadApp(mode=args.mode, port=args.port, kit=args.kit)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
