"""Exercise the real main loop on a private SDL software surface."""
import ctypes
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

import pico2d as p
from pico2d import pico2d as canvas
import sdl2 as s
from sdl2 import sdlttf

from game import main as entry
from game import session as game_session
from game.core import framework
from game.core.loop import FIXED_DT, PHYSICS_HZ, FixedStep
from game.modes import EndingMode, LoadingMode, Mode, PauseMode, PlayMode, TitleMode
from game.world.scene import PlayScene


class MainLoop(unittest.TestCase):
    def test_transitions_defer_hooks_and_quit_defers_cleanup(self):
        hooks = Mock()
        play, pause, loading, title = (Mock(spec=Mode) for _ in range(4))
        for name, mode in (('play', play), ('pause', pause), ('loading', loading), ('title', title)):
            hooks.attach_mock(mode, name)
        play.enter.side_effect = lambda: framework.push_mode(loading)
        self.addCleanup(framework.shutdown)

        framework.change_mode(play)
        framework.push_mode(pause)
        self.assertIsNone(framework.current_mode())
        self.assertEqual(hooks.mock_calls, [])
        self.assertTrue(framework.apply_pending())
        self.assertEqual(hooks.mock_calls, [call.play.enter(), call.play.pause(),
                                           call.pause.enter(), call.pause.pause(), call.loading.enter()])
        self.assertIs(framework.current_mode(), loading)

        hooks.reset_mock()
        framework.pop_mode()
        self.assertIs(framework.current_mode(), loading)
        framework.apply_pending()
        self.assertEqual(hooks.mock_calls, [call.loading.exit(), call.pause.resume()])

        hooks.reset_mock()
        framework.change_mode(title)
        framework.apply_pending()
        self.assertEqual(hooks.mock_calls, [call.pause.exit(), call.play.exit(), call.title.enter()])
        self.assertTrue(framework.running())

        hooks.reset_mock()
        framework.push_mode(pause)
        event = s.SDL_Event()
        event.type = s.SDL_QUIT
        framework.handle_events([event])
        self.assertFalse(framework.running())
        self.assertIs(framework.current_mode(), title)
        self.assertEqual(hooks.mock_calls, [])
        framework.shutdown()
        self.assertEqual(hooks.mock_calls, [call.title.exit()])
        self.assertFalse(framework.apply_pending())

        framework.change_mode(title)
        framework.apply_pending()
        self.assertTrue(framework.running())
        framework.pop_mode()
        framework.apply_pending()
        self.assertFalse(framework.running())
        self.assertIsNone(framework.current_mode())

    def test_reload_failure_pause_resume_and_ending(self):
        from tests.fixtures import empty_level

        def press(key):
            event = s.SDL_Event()
            event.type, event.key.keysym.sym = s.SDL_KEYDOWN, key
            framework.handle_events([event])

        with TemporaryDirectory() as folder, patch.object(p, 'load_image'):
            session = game_session.GameSession(Path(folder) / 'settings.json')
            try:
                scene = PlayScene(empty_level())
                scene.close = Mock(wraps=scene.close)
                play = PlayMode(session, scene)
                framework.change_mode(play)
                framework.apply_pending()
                press(s.SDLK_x)
                self.assertTrue(scene._queued_actions)
                press(s.SDLK_F5)
                self.assertIs(framework.current_mode(), play)
                framework.apply_pending()
                self.assertIsInstance(framework.current_mode(), LoadingMode)
                with patch.object(game_session, 'load_ldtk', side_effect=ValueError('test')):
                    framework.current_mode().after_present()
                framework.apply_pending()
                self.assertIs(session.scene, scene)
                scene.close.assert_not_called()
                self.assertIsInstance(framework.current_mode(), PauseMode)
                self.assertFalse(framework.current_mode().updating)
                self.assertFalse(scene._queued_actions)
                self.assertFalse(scene.held_keys)
                press(s.SDLK_ESCAPE)
                self.assertIsInstance(framework.current_mode(), PauseMode)
                framework.apply_pending()
                self.assertIs(framework.current_mode(), play)
                self.assertFalse(scene.paused)
                scene.complete = True
                play.update(FIXED_DT)
                self.assertIs(framework.current_mode(), play)
                framework.apply_pending()
                self.assertIsInstance(framework.current_mode(), EndingMode)
                self.assertFalse(framework.current_mode().updating)
            finally:
                framework.shutdown()
                session.close()
            scene.close.assert_called_once_with()

    def test_fixed_step_keeps_fraction_caps_catchup_and_drops_reload_time(self):
        stepper = FixedStep(clock=lambda: 0)
        self.assertEqual(PHYSICS_HZ, 60)
        self.assertEqual(stepper.pump(FIXED_DT / 2), 0)
        self.assertAlmostEqual(stepper.alpha, .5)
        self.assertEqual(stepper.pump(FIXED_DT), 1)
        self.assertEqual(stepper.pump(10), 6)
        stepper.reset(20)
        self.assertEqual(stepper.pump(20), 0)
        self.assertEqual(stepper.alpha, 0)
        self.assertEqual(stepper.pump(20 + FIXED_DT), 1)

    def test_legacy_fps_setting_is_ignored_and_dropped_on_save(self):
        import json
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'settings.json'
            path.write_text('{"fps":60,"music":80}', encoding='utf8')
            game = game_session.GameSession(path)
            game.change_setting('music', -1)
            settings = json.loads(path.read_text(encoding='utf8'))
            self.assertEqual(settings['music'], 70)
            self.assertNotIn('fps', settings)

    def test_start_view_switch_reload_and_shutdown(self):
        resources, scenes, modes = {}, [], []
        previous = (getattr(canvas, 'renderer', None), getattr(canvas, 'canvas_width', 640),
                    getattr(canvas, 'canvas_height', 360))
        previous_window = getattr(canvas, 'window', None)

        def open_canvas(*args, sync):
            self.assertFalse(sync)
            s.SDL_Init(s.SDL_INIT_EVENTS)
            sdlttf.TTF_Init()
            surface = s.SDL_CreateRGBSurfaceWithFormat(0,1920,1080,32,s.SDL_PIXELFORMAT_RGBA32)
            renderer = s.SDL_CreateSoftwareRenderer(surface)
            resources.update(surface=surface, renderer=renderer)
            canvas.renderer, canvas.canvas_width, canvas.canvas_height = renderer, 1920, 1080
            canvas.window = None

        def close_canvas():
            self.assertIsNone(framework.current_mode())
            self.assertTrue(all(scene.view is None for scene in scenes))
            s.SDL_DestroyRenderer(resources['renderer'])
            s.SDL_FreeSurface(resources['surface'])
            sdlttf.TTF_Quit()
            s.SDL_QuitSubSystem(s.SDL_INIT_EVENTS)

        def make_scene(data):
            scene = PlayScene(data)
            scene.close = Mock(wraps=scene.close)
            scenes.append(scene)
            return scene

        script = (
            (TitleMode, s.SDLK_RETURN), (TitleMode, None),
            (PlayMode, s.SDLK_F6), (PlayMode, s.SDLK_F5), (LoadingMode, None),
            (PlayMode, s.SDLK_ESCAPE), (PauseMode, s.SDLK_DOWN), (PauseMode, s.SDLK_DOWN),
            (PauseMode, s.SDLK_RETURN), (PauseMode, s.SDLK_DOWN), (PauseMode, s.SDLK_LEFT),
            (PauseMode, s.SDLK_ESCAPE), (PauseMode, s.SDLK_p),
            (PlayMode, s.SDLK_ESCAPE), (PauseMode, s.SDLK_DOWN), (PauseMode, s.SDLK_RETURN),
            (PlayMode, s.SDLK_ESCAPE), (PauseMode, s.SDLK_UP), (PauseMode, s.SDLK_UP),
            (PauseMode, s.SDLK_RETURN), (TitleMode, s.SDLK_UP), (TitleMode, s.SDLK_RETURN),
        )
        next_input = 0
        paused_elapsed = None
        playing_mode = None

        def present():
            nonlocal next_input, paused_elapsed, playing_mode
            mode = framework.current_mode()
            self.assertLess(len(modes), 2 * len(script), 'main loop did not consume events')
            previous_mode = modes[-1] if modes else None
            modes.append(type(mode))
            if isinstance(mode, TitleMode) and mode.wake_start is not None:
                mode.wake_start -= 2
            if isinstance(mode, PauseMode):
                scene = session.scene
                self.assertTrue(scene.paused)
                if paused_elapsed is None:
                    paused_elapsed = scene.elapsed
                self.assertEqual(scene.elapsed, paused_elapsed)
            else:
                paused_elapsed = None
                if isinstance(mode, PlayMode):
                    if previous_mode is PauseMode:
                        self.assertIs(mode, playing_mode)
                    playing_mode = mode
            if next_input < len(script) and type(mode) is script[next_input][0]:
                key = script[next_input][1]
                next_input += 1
                if key is not None:
                    event = s.SDL_Event()
                    event.type, event.key.keysym.sym = s.SDL_KEYDOWN, key
                    self.assertEqual(s.SDL_PushEvent(ctypes.byref(event)), 1)
            s.SDL_RenderPresent(canvas.renderer)

        try:
            with TemporaryDirectory() as folder, patch.object(p, 'open_canvas', open_canvas), patch.object(p, 'close_canvas', close_canvas), \
                 patch.object(p, 'update_canvas', present), patch.object(s, 'SDL_SetWindowTitle'), \
                 patch.object(game_session, 'PlayScene', make_scene), \
                 patch.object(s, 'SDL_Delay') as delay:
                session = game_session.GameSession(Path(folder) / 'settings.json')

                with patch.object(entry, 'GameSession', return_value=session):
                    entry.main()
                self.assertEqual(game_session.GameSession(session.settings_file).volumes['master'], 90)
            self.assertEqual(modes[:3], [TitleMode, TitleMode, PlayMode])
            self.assertEqual(modes.count(LoadingMode), 1)
            self.assertEqual(modes[-2:], [TitleMode, TitleMode])
            self.assertEqual(next_input, len(script))
            self.assertIsNone(framework.current_mode())
            self.assertIsNone(session.scene)
            self.assertEqual(len(scenes), 2)
            for scene in scenes:
                scene.close.assert_called_once_with()
            delay.assert_not_called()
        finally:
            canvas.renderer, canvas.canvas_width, canvas.canvas_height = previous
            canvas.window = previous_window
