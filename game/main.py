"""Gleam entry point: python game/main.py or python -m game.main."""
import argparse
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pico2d as p
import sdl2 as s

from game.core import framework
from game.core.display import LOGICAL_SIZE, configure_display
from game.core.loop import run as run_loop
from game.modes import TitleMode
from game.session import GameSession


def main(*, vsync=False, profile=False):
    s.SDL_SetHint(s.SDL_HINT_RENDER_SCALE_QUALITY, b'0')
    s.SDL_SetHintWithPriority(s.SDL_HINT_RENDER_VSYNC, b'1' if vsync else b'0', s.SDL_HINT_OVERRIDE)
    p.open_canvas(*LOGICAL_SIZE, sync=vsync)
    session = None
    try:
        session = GameSession()
        session.apply_settings()
        configure_display(profile)
        framework.change_mode(TitleMode(session))
        framework.apply_pending()
        run_loop(profile=profile)
    finally:
        try:
            framework.shutdown()
        finally:
            try:
                if session is not None:
                    session.close()
            finally:
                p.close_canvas()


def run():
    parser = argparse.ArgumentParser(description='Run GLEAM.')
    parser.add_argument('--vsync', action='store_true', help='Sync presentation to the display.')
    parser.add_argument('--perf', action='store_true', help='Print renderer and frame timings.')
    args = parser.parse_args()
    main(vsync=args.vsync, profile=args.perf)


if __name__ == '__main__':
    run()
