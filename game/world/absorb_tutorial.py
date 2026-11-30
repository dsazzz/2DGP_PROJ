"""첫 흡수부터 회복한 공중 점프까지 안내한다."""
import sdl2 as s


TUTORIAL_LEVEL = 'Level_0'

APPROACH_LEAD = 160
TAKEOFF_LEAD = 176
JUMP_BEFORE_DASH = .17
SLOW_DISTANCE = 90
FOCUS_TIME = .24
PROMPT_TIME = .18
FRAMING_TIME = .32
SHIFT_KEYS = (s.SDLK_LSHIFT, s.SDLK_RSHIFT)


class FirstAbsorbTutorial:
    def __init__(self, scene, movement_keys, jump_keys):
        self.scene = scene
        self.source = min(scene.sources, key=lambda source: source.area.left)
        self.movement_keys = movement_keys
        self.jump_keys = jump_keys
        self.takeoff_x = self.source.area.left - TAKEOFF_LEAD
        self.reset()

    def reset(self):
        self.phase = 'approach'
        self.focus = self.prompt = self.particle_age = 0.0
        self.jump_prompt = 0.0
        self.framing = 0.0
        self._held = {}
        self._redirect = (0, 0)

    @property
    def active(self):
        return self.phase not in ('approach', 'landing', 'done')

    @property
    def time_scale(self):
        if self.phase in ('wait', 'wait_jump'):
            return 0.0
        if self.phase == 'dash':
            return 1.0 - .78 * self.focus
        if self.phase in ('confirm', 'redirect'):
            return 1.0 - .55 * self.focus
        return 1.0

    @property
    def controls(self):
        if self.phase not in ('approach', 'settle', 'run'):
            return 0.0
        fade_in = min(1.0, self.scene.elapsed / PROMPT_TIME)
        distance = self.takeoff_x - self.scene.player.x
        fade_out = min(1.0, max(0.0, distance / 64))
        return min(fade_in, fade_out)

    def advance_frame(self, dt):
        player = self.scene.player
        near_source = self.source.area.left - player.body.right <= SLOW_DISTANCE
        if self.phase in ('wait', 'wait_jump') or (self.phase == 'dash' and near_source):
            self.focus = min(1.0, self.focus + dt / FOCUS_TIME)
        else:
            self.focus = max(0.0, self.focus - dt / FOCUS_TIME)
        fade = dt / PROMPT_TIME
        self.prompt = max(0.0, min(1.0, self.prompt + (fade if self.phase == 'wait' else -fade)))
        self.jump_prompt = max(0.0, min(1.0, self.jump_prompt
                                        + (fade if self.phase == 'wait_jump' else -fade)))
        if self.active:
            self.framing = min(1.0, self.framing + dt / FRAMING_TIME)
        else:
            self.framing = max(0.0, self.framing - dt / FRAMING_TIME)
        self.particle_age += dt * max(.13, self.time_scale)

    def handle_events(self, events):
        direction = (0, 0)
        for index, event in enumerate(events):
            if event.type not in (s.SDL_KEYDOWN, s.SDL_KEYUP):
                continue
            key = event.key.keysym.sym
            if event.type == s.SDL_KEYUP:
                self._held.pop(key, None)
            elif event.key.repeat:
                continue
            elif self.phase == 'wait_jump' and key in self.jump_keys:
                self._finish('landing')
                self.scene.handle_events(events[index:])
                return
            elif key in self.movement_keys or key in SHIFT_KEYS:
                self._held[key] = None
                if self.phase == 'wait' and any(button in self._held for button in SHIFT_KEYS):
                    axes = self.scene.axes(self._held)
                    if axes != (0, 0):
                        direction = axes
        if direction != (0, 0):
            self._redirect = direction
            self.phase = 'confirm'

    def pause(self):
        self._held.clear()

    def _press(self, key):
        event = s.SDL_Event()
        event.type = s.SDL_KEYDOWN
        event.key.keysym.sym = key
        self.scene.handle_events([event])

    def _finish(self, phase='done'):
        self.phase = phase
        self.scene._clear_input()
        self.scene.held_keys.update((key, None) for key in self._held if key in self.movement_keys)
        self._held.clear()

    def update(self, dt):
        scene, player = self.scene, self.scene.player
        if self.phase in ('wait', 'wait_jump'):
            return
        if (self.phase == 'approach' and not self.source.consumed and player.state != 'DEAD'
                and self.takeoff_x - APPROACH_LEAD <= player.x < self.source.area.left):
            self._held = {key: None for key in scene.held_keys if key in self.movement_keys}
            scene._clear_input()
            self.phase = 'run' if player.grounded and player.dash_left == 0 else 'settle'
        if not self.active:
            scene.update(dt)
            if self.phase == 'landing' and player.grounded:
                if player.body.right <= self.source.area.left:
                    scene.restart()
                else:
                    self.phase = 'done'
            return

        if self.phase == 'settle':
            # 이미 시작한 점프나 대시가 발판 위에서 끝날 때까지 기다린다.
            scene.update(dt)
            if player.state == 'DEAD':
                self._held.clear()
                self._finish()
            elif player.grounded and player.dash_left == 0:
                self.phase = 'run'
            return

        if self.phase in ('run', 'jump', 'dash'):
            scene.held_keys[s.SDLK_RIGHT] = None
        if self.phase == 'run' and player.x >= self.takeoff_x:
            self._press(s.SDLK_SPACE)
            self.phase = 'jump'
        elif self.phase == 'jump':
            if player.jump_age >= JUMP_BEFORE_DASH:
                scene.held_keys.pop(s.SDLK_SPACE, None)
                self._press(s.SDLK_LSHIFT)
                self.phase = 'dash'
            else:
                scene.held_keys[s.SDLK_SPACE] = None
        elif self.phase == 'confirm':
            if not scene.try_absorb(self._redirect):
                self.phase = 'wait'
                return
            scene.held_keys.clear()
            self.phase = 'redirect'
        scene.update(dt)

        if player.state == 'DEAD':
            self._held.clear()
            self._finish()
        elif self.phase == 'run' and (not player.grounded or player.contact.hit_right):
            self._finish()
        elif self.phase == 'jump' and player.grounded:
            self._finish()
        elif self.phase == 'dash':
            if player.dash_left > 0 and self.source.area.overlaps(player.body):
                self.phase = 'wait'
            elif player.dash_left == 0:
                self._finish()
        elif self.phase == 'redirect' and player.dash_left == 0:
            if player.can_jump and not player.grounded:
                self.phase = 'wait_jump'
            else:
                self._finish('landing')
