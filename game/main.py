"""Gleam entry point: python game/main.py or python -m game.main."""
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pico2d as p
from pico2d import pico2d as canvas
import sdl2 as s

from game.core import framework
from game.core.display import LOGICAL_SIZE, configure_display
from game.core.loop import run as run_loop
from game.modes import TitleMode
from game.session import GameSession


def main():
    s.SDL_SetHint(s.SDL_HINT_RENDER_SCALE_QUALITY, b'0')
    s.SDL_SetHintWithPriority(s.SDL_HINT_RENDER_VSYNC, b'0', s.SDL_HINT_OVERRIDE)
    canvas.lattice_on = False
    p.open_canvas(*LOGICAL_SIZE, sync=False)
    session = None
    try:
        session = GameSession()
        session.apply_settings()
        configure_display()
        framework.change_mode(TitleMode(session))
        framework.apply_pending()
        run_loop()
    finally:
        try:
            framework.shutdown()
        finally:
            try:
                if session is not None:
                    session.close()
            finally:
                p.close_canvas()


if __name__ == '__main__':
    main()
