"""타이틀·로딩·플레이·일시정지·완료 모드."""
from time import perf_counter

import pico2d as p
from pico2d import pico2d as canvas
import sdl2 as s

from game.core import framework
from game.core.display import LOGICAL_SIZE, VIEW_SIZES, WINDOW_SIZE
from game.core.paths import ART_ROOT


TITLE_ITEMS = ('게임 시작', '환경 설정', '게임 종료')
VIEW_KEYS = dict(zip((s.SDLK_F6, s.SDLK_F7, s.SDLK_F8, s.SDLK_F9, s.SDLK_F10), VIEW_SIZES))


def pressed_key(event):
    if event.type == s.SDL_KEYDOWN and not event.key.repeat:
        return event.key.keysym.sym
    return None


class Mode:
    updating = False

    def __init__(self, session):
        self.session = session

    def enter(self):
        pass

    def exit(self):
        pass

    def pause(self):
        pass

    def resume(self):
        pass

    def handle_events(self, events):
        pass

    def update(self, dt):
        pass

    def draw(self, alpha):
        pass

    def after_present(self):
        pass


class TitleMode(Mode):
    def enter(self):
        folder = ART_ROOT / 'environment/backgrounds'
        self.sleep = p.load_image(str(folder / 'title-sleep.png'))
        self.awake = p.load_image(str(folder / 'title-awake.png'))
        self.wake_start = None
        self.session.menu.reset()

    def exit(self):
        self.sleep = self.awake = None

    def handle_events(self, events):
        if self.wake_start is not None:
            return
        for event in events:
            key = pressed_key(event)
            if key is None:
                continue
            action = self.session.menu.handle(key, self.session)
            if action == 'start':
                self.wake_start = perf_counter()
                return
            if action == 'quit':
                framework.request_quit()
                return

    def draw_items(self, menu):
        for row, item in enumerate(TITLE_ITEMS):
            active = row == menu.selected
            color = (255, 225, 132) if active else (246, 246, 246)
            y = 440 - row * 55
            menu.label(item, 40, 172, y, color, glow=active)
            if active:
                menu.draw_cursor(136, y)

    def draw(self, alpha):
        game = self.session
        s.SDL_RenderSetLogicalSize(canvas.renderer, *WINDOW_SIZE)
        canvas.canvas_width, canvas.canvas_height = WINDOW_SIZE
        try:
            self.sleep.draw(960, 540)
            if self.wake_start is not None:
                age = perf_counter() - self.wake_start
                # 눈 주위만 바꾸어 배경과 몸의 위치를 유지한다.
                opacity = min(1.0, max(0.0, (age - .22) / .16))
                s.SDL_SetTextureAlphaMod(self.awake.texture, round(255 * opacity))
                self.awake.draw(860, 476)
                return
            game.menu.label('GLEAM', 178, 145, 824, (248, 248, 246), font_name='georgia.ttf')
            if game.menu.settings:
                game.menu.draw_settings(game)
            else:
                self.draw_items(game.menu)
        finally:
            s.SDL_RenderSetLogicalSize(canvas.renderer, *LOGICAL_SIZE)
            canvas.canvas_width, canvas.canvas_height = LOGICAL_SIZE

    def after_present(self):
        if self.wake_start is not None and perf_counter() - self.wake_start >= 1.05:
            framework.change_mode(LoadingMode(self.session))


class WorldMode(Mode):
    def _set_paused(self, paused):
        scene = self.session.scene
        if scene is not None:
            scene.paused = paused
            scene._clear_input()

    def enter(self):
        self._set_paused(not self.updating)

    def resume(self):
        self._set_paused(not self.updating)

    def draw(self, alpha):
        if self.session.scene is not None:
            self.session.scene.draw(alpha if self.updating else 1.0)
        else:
            p.clear_canvas()


class PlayMode(WorldMode):
    updating = True

    def __init__(self, session, scene):
        super().__init__(session)
        self.scene = scene

    def enter(self):
        self.session.scene = self.scene
        if self.scene.view is not None:
            self.session.apply_view()
        super().enter()

    def pause(self):
        self._set_paused(True)

    def exit(self):
        self.scene.close()
        self.session.scene = None

    def handle_events(self, events):
        session = self.session
        for i, event in enumerate(events):
            key = pressed_key(event)
            lost_focus = (event.type == s.SDL_WINDOWEVENT
                          and event.window.event == s.SDL_WINDOWEVENT_FOCUS_LOST)
            if key in (s.SDLK_p, s.SDLK_ESCAPE, s.SDLK_F5) or lost_focus:
                session.scene.handle_events(events[:i])
                if key in (s.SDLK_p, s.SDLK_ESCAPE):
                    session.menu.play_sound('back')
                if key == s.SDLK_F5:
                    framework.push_mode(LoadingMode(session, self))
                else:
                    framework.push_mode(PauseMode(session))
                return
            if key in VIEW_KEYS:
                session.view_mode = VIEW_KEYS[key]
                session.apply_view()
        session.scene.handle_events(events)

    def update(self, dt):
        scene = self.session.scene
        scene.update(dt)
        if scene.complete:
            framework.push_mode(EndingMode(self.session))


class PauseMode(WorldMode):
    def enter(self):
        self._restart_requested = False
        super().enter()
        self.session.menu.reset()

    def exit(self):
        if self._restart_requested:
            self.session.scene.restart()

    def resume(self):
        super().resume()
        self.session.menu.reset()

    def handle_events(self, events):
        session = self.session
        for event in events:
            key = pressed_key(event)
            if key is None:
                continue
            if not session.menu.settings and key in (s.SDLK_p, s.SDLK_r, s.SDLK_F5):
                if key == s.SDLK_F5:
                    framework.push_mode(LoadingMode(session, self))
                    return
                if key == s.SDLK_p:
                    session.menu.play_sound('back')
                    action = 'play'
                else:
                    session.menu.play_sound('confirm')
                    action = 'restart'
            else:
                action = session.menu.handle(key, session, paused=True)

            if action in ('restart', 'play'):
                self._restart_requested = action == 'restart'
                framework.pop_mode()
                return
            if action == 'title':
                framework.change_mode(TitleMode(session))
                return
            if action == 'quit':
                framework.request_quit()
                return

    def draw(self, alpha):
        self.session.menu.draw_pause(self.session)


class LoadingMode(WorldMode):
    def __init__(self, session, previous=None):
        super().__init__(session)
        self.previous = previous

    def enter(self):
        super().enter()
        # 첫 로딩 중에는 마지막 타이틀 화면을 보여 준다.
        if self.previous is None:
            self._load()

    def after_present(self):
        self._load()

    def _load(self):
        session = self.session
        scene = session.load_level()
        if scene is not None:
            framework.change_mode(PlayMode(session, scene))
        elif self.previous is None:
            framework.request_quit()
        else:
            framework.pop_mode()
            if isinstance(self.previous, EndingMode):
                framework.pop_mode()
            if not isinstance(self.previous, PauseMode):
                framework.push_mode(PauseMode(session))


class EndingMode(WorldMode):
    def handle_events(self, events):
        if any(pressed_key(event) in (s.SDLK_F5, s.SDLK_RETURN, s.SDLK_r) for event in events):
            framework.push_mode(LoadingMode(self.session, self))
