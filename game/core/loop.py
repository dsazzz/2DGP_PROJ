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


def run(*, profile=False):
    stepper = FixedStep(clock=perf_counter)
    frame_time = stepper.previous
    sample_start = perf_counter()
    frames = update_steps = 0
    update_total = draw_total = present_total = 0.0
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
        if profile:
            update_start = perf_counter()
        executed = 0
        for _ in range(steps):
            mode.update(FIXED_DT)
            executed += 1
            if not mode.time_scale or framework.has_pending() or not framework.running():
                break
        if not framework.running():
            break
        draw_start = perf_counter()
        if profile and executed:
            update_steps += executed
            update_total += draw_start - update_start
        mode.draw(stepper.alpha)
        present_start = perf_counter()
        p.update_canvas()
        presented = perf_counter()
        if profile:
            frames += 1
            draw_total += present_start - draw_start
            present_total += presented - present_start
            sample_time = presented - sample_start
            if sample_time >= 1:
                update_ms = update_total * 1000 / update_steps if update_steps else 0.0
                print(f'{frames / sample_time:6.1f} FPS | '
                      f'update {update_ms:.2f} ms/step | '
                      f'draw {draw_total * 1000 / frames:.2f} ms | '
                      f'present {present_total * 1000 / frames:.2f} ms', flush=True)
                sample_start = presented
                frames = update_steps = 0
                update_total = draw_total = present_total = 0.0
        mode.after_present()
        if framework.running() and framework.apply_pending():
            stepper.reset()
            frame_time = stepper.previous
