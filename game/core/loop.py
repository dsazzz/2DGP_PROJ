"""SDL 입력 수집, 고정 물리 갱신, 화면 출력 루프."""
import ctypes
from time import perf_counter

import pico2d as p
import sdl2 as s

from game.core import framework


PHYSICS_HZ = 60
FIXED_DT = 1 / PHYSICS_HZ


class FixedStep:
    def __init__(self, *, clock=perf_counter, fixed_dt=FIXED_DT):
        self._clock = clock
        self.fixed_dt = fixed_dt
        self.reset()

    def pump(self, now=None, *, time_scale=1.0):
        """흐른 시간을 누적하고 이번에 실행할 틱 수를 반환한다."""
        now = self._clock() if now is None else now
        self.accumulator += min(max(now - self.previous, 0.0), 0.1) * time_scale
        self.previous = now
        steps = int((self.accumulator + self.fixed_dt * 1e-9) / self.fixed_dt)
        self.accumulator = max(0.0, self.accumulator - steps * self.fixed_dt)
        return steps

    def reset(self, now=None):
        """이전 장면의 남은 시간과 경과 시간을 비운다."""
        self.accumulator = 0.0
        self.previous = self._clock() if now is None else now

    @property
    def alpha(self):
        return self.accumulator / self.fixed_dt


def poll_events():
    events = []
    event = s.SDL_Event()
    while s.SDL_PollEvent(ctypes.byref(event)):
        events.append(event)
        event = s.SDL_Event()
    return events


def run():
    stepper = FixedStep(clock=perf_counter)
    frame_time = stepper.previous
    while framework.running():
        framework.handle_events(poll_events())
        if not framework.running():
            break
        mode = framework.current_mode()
        now = perf_counter()
        mode.advance_frame(min(max(now - frame_time, 0.0), 0.1))
        frame_time = now
        steps = (stepper.pump(now, time_scale=mode.time_scale)
                 if mode.updating and not framework.has_pending() else 0)
        for _ in range(steps):
            mode.update(FIXED_DT)
            if not mode.time_scale or framework.has_pending() or not framework.running():
                break
        if not framework.running():
            break
        mode.draw(stepper.alpha)
        p.update_canvas()
        mode.after_present()
        if framework.running() and framework.apply_pending():
            stepper.reset()
            frame_time = stepper.previous
