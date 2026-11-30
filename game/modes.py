"""타이틀·로딩·플레이·일시정지·엔딩 모드."""
from time import perf_counter

import pico2d as p
from pico2d import pico2d as canvas
import sdl2 as s

from game.core import framework
from game.core.display import LOGICAL_SIZE, VIEW_SIZES, WINDOW_SIZE
from game.core.paths import ART_ROOT
from game.world.constellation import CONSTELLATION_LEVEL, FINALE_TIME
from game.world.scene import HORIZONTAL_KEYS, VERTICAL_KEYS


TITLE_ITEMS = ('게임 시작', '환경 설정', '게임 종료')
VIEW_KEYS = dict(zip((s.SDLK_F6, s.SDLK_F7, s.SDLK_F8, s.SDLK_F9, s.SDLK_F10), VIEW_SIZES))
LEVEL_ARRIVAL_TIME = .48
ENDING_FADE_OUT_TIME = 1.25
ENDING_FADE_IN_TIME = 1.7


def fade_progress(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def draw_black_fade(opacity):
    if opacity > 0:
        renderer = canvas.renderer
        s.SDL_SetRenderDrawBlendMode(renderer, s.SDL_BLENDMODE_BLEND)
        s.SDL_SetRenderDrawColor(renderer, 0, 0, 0, round(255 * opacity))
        s.SDL_RenderFillRect(renderer, None)


def pressed_key(event):
    if event.type == s.SDL_KEYDOWN and not event.key.repeat:
        return event.key.keysym.sym
    return None


class Mode:
    updating = False
    time_scale = 1.0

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

    def advance_frame(self, dt):
        self.session.audio.music.advance(dt)

    def draw(self, alpha):
        pass

    def after_present(self):
        pass


class TitleMode(Mode):
    def enter(self):
        self.session.audio.music.stop()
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
            if key == s.SDLK_F4:
                framework.push_mode(LoadingMode(self.session, self, identifier=CONSTELLATION_LEVEL))
                return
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

    def __init__(self, session, scene, *, run_in=False):
        super().__init__(session)
        self.scene = scene
        self._arrival_age = 0.0 if run_in and scene.constellation is None else None
        self._ending_fade_age = None
        self._starlight_revision = scene.player.reset_revision

    def enter(self):
        self.session.scene = self.scene
        self.session.play_level_music(self.scene.data.get('identifier'))
        if self.scene.view is not None:
            self.session.apply_view()
        super().enter()

    def pause(self):
        self._set_paused(True)
        self.session.audio.set_starlight_paused(True)
        if self.scene.absorb_tutorial is not None:
            self.scene.absorb_tutorial.pause()

    def resume(self):
        super().resume()
        if not self._starlight_interrupted():
            self.session.audio.set_starlight_paused(False)

    def exit(self):
        self.session.audio.stop_starlight()
        self.scene.close()
        self.session.scene = None

    def handle_events(self, events):
        if self._ending_fade_age is not None:
            return
        session = self.session
        for i, event in enumerate(events):
            key = pressed_key(event)
            lost_focus = (event.type == s.SDL_WINDOWEVENT
                          and event.window.event == s.SDL_WINDOWEVENT_FOCUS_LOST)
            if key in (s.SDLK_p, s.SDLK_ESCAPE, s.SDLK_F4, s.SDLK_F5) or lost_focus:
                self._handle_scene_events(events[:i])
                if key in (s.SDLK_p, s.SDLK_ESCAPE):
                    session.audio.play_menu_sound('back')
                if key in (s.SDLK_F4, s.SDLK_F5):
                    identifier = CONSTELLATION_LEVEL if key == s.SDLK_F4 else None
                    framework.push_mode(LoadingMode(session, self, identifier=identifier))
                else:
                    framework.push_mode(PauseMode(session))
                return
            if key in VIEW_KEYS:
                session.view_mode = VIEW_KEYS[key]
                session.apply_view()
        self._handle_scene_events(events)

    def _handle_scene_events(self, events):
        puzzle = self.scene.constellation
        if puzzle is not None:
            for event in events:
                key = pressed_key(event)
                if key == s.SDLK_TAB and puzzle.solved_age is None:
                    puzzle.observing = not puzzle.observing
                    self.scene._clear_input()
                    return
                if key == s.SDLK_r:
                    self.scene.restart(full=True)
                    return
            if puzzle.observing or puzzle.zoom_age > 0 or puzzle.solved_age is not None:
                return
        if self._arrival_age is not None:
            # 입장 중에는 방향만 기억하고 점프와 대시는 받지 않는다.
            self.scene.handle_events(event for event in events
                                     if event.type in (s.SDL_KEYDOWN, s.SDL_KEYUP)
                                     and (event.key.keysym.sym in HORIZONTAL_KEYS
                                          or event.key.keysym.sym in VERTICAL_KEYS))
            return
        tutorial = self.scene.absorb_tutorial
        if tutorial is not None and tutorial.active:
            tutorial.handle_events(events)
        else:
            self.scene.handle_events(events)

    @property
    def time_scale(self):
        if self._arrival_age is not None or self._ending_fade_age is not None:
            return 0.0
        puzzle = self.scene.constellation
        if puzzle is not None:
            return puzzle.time_scale(self.scene.player)
        tutorial = self.scene.absorb_tutorial
        return 1.0 if tutorial is None else tutorial.time_scale

    def advance_frame(self, dt):
        super().advance_frame(dt)
        if self._ending_fade_age is not None:
            self._ending_fade_age = min(ENDING_FADE_OUT_TIME, self._ending_fade_age + dt)
            return
        if self._arrival_age is not None:
            self._arrival_age = min(LEVEL_ARRIVAL_TIME, self._arrival_age + dt)
            return
        puzzle = self.scene.constellation
        if puzzle is not None:
            if puzzle.solved_age is not None and self.scene.player.dash_left <= 0:
                puzzle.observing = True
            puzzle.advance(dt)
            if puzzle.solved_age is not None and puzzle.solved_age >= FINALE_TIME:
                self.scene.complete = True
                self._ending_fade_age = 0.0
                return
        if not self._starlight_interrupted():
            view = self.scene.view
            sparkles = view is not None and view.player.sparkles_active
            if puzzle is not None and puzzle.solved_age is not None:
                sparkles = puzzle.solved_age < 1.8
            self.session.audio.update_starlight(sparkles, dt)
        tutorial = self.scene.absorb_tutorial
        if tutorial is not None:
            tutorial.advance_frame(dt)

    def _starlight_interrupted(self):
        player = self.scene.player
        interrupted = player.state == 'DEAD' or player.reset_revision != self._starlight_revision
        if interrupted:
            self._starlight_revision = player.reset_revision
            self.session.audio.stop_starlight()
        return interrupted

    def update(self, dt):
        scene = self.session.scene
        if scene.absorb_tutorial is None:
            scene.update(dt)
        else:
            scene.absorb_tutorial.update(dt)
        self._starlight_interrupted()
        if scene.complete:
            self.session.audio.stop_starlight()
            identifier = self.session.next_level_identifier()
            if identifier is not None:
                framework.push_mode(LoadingMode(self.session, self, identifier=identifier))
            else:
                self._ending_fade_age = 0.0

    def draw(self, alpha):
        if self._arrival_age is not None:
            remaining = 1 - self._arrival_age / LEVEL_ARRIVAL_TIME
            self.scene.draw(1.0, arrival=(self._arrival_age, remaining))
            return
        super().draw(alpha if self.time_scale else 1.0)
        puzzle = self.scene.constellation
        if puzzle is not None and puzzle.observing and puzzle.solved_age is None:
            self.session.menu.label('Tab  플레이', 23, 480, 42, (209, 230, 238), centered=True)
        tutorial = self.scene.absorb_tutorial
        if tutorial is not None:
            if tutorial.controls:
                self.session.menu.draw_tutorial_controls(tutorial.controls)
            if tutorial.jump_prompt:
                self.session.menu.draw_recovered_jump_prompt(tutorial.jump_prompt)
            elif tutorial.prompt:
                self.session.menu.draw_absorb_prompt(tutorial.prompt)
        if self._ending_fade_age is not None:
            draw_black_fade(fade_progress(self._ending_fade_age / ENDING_FADE_OUT_TIME))

    def after_present(self):
        if self._arrival_age == LEVEL_ARRIVAL_TIME:
            self._arrival_age = None
        if self._ending_fade_age == ENDING_FADE_OUT_TIME:
            framework.change_mode(EndingMode(self.session, self.scene.data.get('identifier')))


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
                    session.audio.play_menu_sound('back')
                    action = 'play'
                else:
                    session.audio.play_menu_sound('confirm')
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
    def __init__(self, session, previous=None, *, identifier=None):
        super().__init__(session)
        self.previous = previous
        self.identifier = identifier

    def enter(self):
        super().enter()
        # 타이틀과 엔딩에서는 직전에 제출한 화면 위에서 로딩한다.
        if self.previous is None or isinstance(self.previous, (TitleMode, EndingMode)):
            self._load()

    def after_present(self):
        self._load()

    def _load(self):
        session = self.session
        scene = session.load_level(self.identifier)
        if scene is not None:
            run_in = self.previous is None or self.identifier is not None
            framework.change_mode(PlayMode(session, scene, run_in=run_in))
        elif self.previous is None:
            framework.request_quit()
        else:
            framework.pop_mode()
            if not isinstance(self.previous, (PauseMode, TitleMode, EndingMode)):
                framework.push_mode(PauseMode(session))


class EndingMode(Mode):
    def __init__(self, session, identifier):
        super().__init__(session)
        self.identifier = identifier
        self.age = 0.0

    def enter(self):
        self.background = p.load_image(str(ART_ROOT / 'environment/backgrounds/end.png'))

    def exit(self):
        self.background = None

    def handle_events(self, events):
        for event in events:
            key = pressed_key(event)
            if key == s.SDLK_ESCAPE:
                framework.change_mode(TitleMode(self.session))
                return
            if key in (s.SDLK_F5, s.SDLK_RETURN, s.SDLK_r):
                framework.push_mode(LoadingMode(self.session, self, identifier=self.identifier))
                return

    def advance_frame(self, dt):
        super().advance_frame(dt)
        self.age = min(ENDING_FADE_IN_TIME, self.age + dt)

    def draw(self, alpha):
        width, height = WINDOW_SIZE
        s.SDL_RenderSetLogicalSize(canvas.renderer, width, height)
        canvas.canvas_width, canvas.canvas_height = width, height
        try:
            self.background.draw(width / 2, height / 2, width, height)
            draw_black_fade(1 - fade_progress(self.age / ENDING_FADE_IN_TIME))
            opacity = fade_progress((self.age - .65) / (ENDING_FADE_IN_TIME - .65))
            if opacity > 0:
                self.session.menu.label('Thank you', 62, 1510, 946, (255, 255, 255),
                                        font_name='georgia.ttf', opacity=opacity)
        finally:
            s.SDL_RenderSetLogicalSize(canvas.renderer, *LOGICAL_SIZE)
            canvas.canvas_width, canvas.canvas_height = LOGICAL_SIZE
