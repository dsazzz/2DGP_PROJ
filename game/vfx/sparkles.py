"""흡수 성공 때만 재생하는 Python 별 부스트. 기본 상태에서는 그리지 않는다.

별 파티클은 pixelfx collect-burst / Sprite Fusion pickup의 기법을 참고했다.
https://www.spritefusion.com/pixel-art-vfx/pickup — MIT, Copyright (c) 2026 Hugo Duprez.
라이선스와 출처는 이 폴더의 LICENSE·NOTICE.md에 보존한다.
"""
import math
from functools import lru_cache

import numpy as np

from .painter import Frame, Painter, TAU, clamp, fit, rand


DURATION = 1.4
BURST_TIME = .3
BURST_SIZE = 144
_BURST_FPS = 60
_BURST_COLUMNS = 6
_BURST_FRAMES = round(BURST_TIME * _BURST_FPS)
_BURST_ROWS = math.ceil(_BURST_FRAMES / _BURST_COLUMNS)
_BURST_PALETTE = ('#9a512b', '#bd7137', '#da9249', '#efa849',
                  '#ffc575', '#ffe1a0', '#ffebc1', '#fff8df')


def _absorb_burst(p, t):
    if not 0 <= t < BURST_TIME:
        return
    colors = fit(_BURST_PALETTE)
    core = clamp(1 - t / .05)
    _star(p, 0, 0, 10 * core, colors, core)

    for index in range(9):
        age = t - .018 * rand(71, index)
        life = .17 + .10 * rand(72, index)
        if not 0 < age < life:
            continue
        angle = index * TAU / 9 + .45 * rand(73, index)
        distance = 5 + (25 + 30 * rand(74, index)) * (1 - math.exp(-20 * age))
        x, y = math.cos(angle) * distance, math.sin(angle) * distance * .86
        size = (2.5 + 4.5 * rand(75, index)) * (1 - .72 * age / life)
        fade = clamp((life - age) / .075)
        _star(p, x, y, size, colors, fade)
        if index % 2 == 0:
            p.blend(x * .64 - y * .13, y * .64 + x * .13, colors[5], fade * .76)


@lru_cache(maxsize=1)
def _burst_atlas():
    atlas = np.zeros((_BURST_ROWS * BURST_SIZE, _BURST_COLUMNS * BURST_SIZE, 4), dtype=np.uint8)
    frame = Frame(BURST_SIZE, BURST_SIZE)
    painter = Painter(frame).place(BURST_SIZE // 2, BURST_SIZE // 2)
    for index in range(_BURST_FRAMES):
        frame.clear()
        _absorb_burst(painter, index / _BURST_FPS)
        row, col = divmod(index, _BURST_COLUMNS)
        x, y = col * BURST_SIZE, row * BURST_SIZE
        atlas[y:y+BURST_SIZE, x:x+BURST_SIZE] = frame.rgba()
    return atlas


class AbsorbBurst:
    """흡수원에서 튀는 별 아틀라스를 장면 안에서 공유한다."""
    h = _BURST_ROWS * BURST_SIZE

    def __init__(self):
        from .pico import StreamingTexture
        self.atlas = StreamingTexture()

    @property
    def texture(self):
        return self.atlas.texture

    def preload(self):
        if self.texture is None:
            self.atlas.upload(_burst_atlas())

    def draw(self, x, y, age, width, height):
        from game.core.rendering import draw_clip
        self.preload()
        index = min(_BURST_FRAMES - 1, int(age * _BURST_FPS))
        row, col = divmod(index, _BURST_COLUMNS)
        draw_clip(self, col * BURST_SIZE, self.h - (row + 1) * BURST_SIZE, BURST_SIZE, BURST_SIZE,
                  0, '', x, y, width, height)

    def close(self):
        self.atlas.close()


def _star(p, x, y, radius, colors, alpha=1):
    if radius < .6 or alpha <= 0:
        return
    # 별의 외곽은 밝기를 부드럽게 낮춘다. 디더 점무늬로 모양을 깨뜨리지 않는다.
    pixels = {}
    for dx in range(-round(radius * .8), round(radius * .8) + 1):
        pixels[dx, 1] = 3
        pixels[dx, 0] = 5
    for dy in range(-round(radius), round(radius) + 1):
        pixels[0, dy] = 5
    core = max(1, radius * .5)
    for row in range(-math.ceil(core), math.ceil(core) + 1):
        width = max(0, radius * .35 * (1 - abs(row) / (core + .5)) ** 2)
        for dx in range(-round(width), round(width) + 1):
            pixels[dx, row] = 7
    for dx in range(-round(radius * .45), round(radius * .45) + 1):
        pixels[dx, 0] = 7
    for dy in range(-round(radius * .55), round(radius * .55) + 1):
        pixels[0, dy] = 7
    for (dx, dy), tone in pixels.items():
        p.blend(math.floor(x) + dx, math.floor(y) + dy, colors[tone], alpha)


def absorb_boost(p, t, o):
    """발 기준 좌표. 재대시하는 여우를 따라가는 작은 별."""
    if t < 0 or t >= DURATION:
        return
    gold, cyan = fit(o['palette']), fit(o['accent_palette'])
    stage, seed = o.get('stage', 2), o.get('seed', 149)
    cx, cy = -4, -28

    for i in range(8):
        a = t - rand(seed, i, 1) * .02
        life = .2 + rand(seed, i, 2) * .2
        if not 0 < a < life:
            continue
        angle = i / 8 * TAU + (rand(seed, i, 3) - .5) * .5
        speed = 240 + rand(seed, i, 4) * 180
        travel = (1 - math.exp(-a * 7)) / 7
        vx, vy = math.cos(angle) * speed - 80, math.sin(angle) * speed * .8 - 18
        x, y = cx + vx * travel, cy + vy * travel
        fade = clamp((life - a) / .12)
        colors = cyan if stage == 3 and i % 4 == 0 else gold
        p.blend(x, y, colors[7], fade * .65)

    for i, (sx, sy, delay) in enumerate(((-42, -62, .02), (42, -36, .06),
                                        (-18, 4, .12), (22, -84, .2),
                                        (-70, -28, .3), (-4, -94, .4))):
        a, life = t - delay, .32 + rand(seed, i, 8) * .12
        if not 0 < a < life:
            continue
        u = a / life
        size = (8 + rand(seed, i, 9) * 4) * min(1, u / .12) * (1 - u) ** .65
        x, y = sx - a * 18, sy - a * 10
        colors = cyan if stage == 3 and i % 3 == 0 else gold
        _star(p, x, y, size, colors, clamp((life - a) / .13))

    # 후속 별은 서로 다른 시점에 생기고 줄어든다.
    fade_out = clamp((DURATION - t) / .22)
    for i in range(28):
        a = t - (.1 + i * .032 + rand(seed, i, 11) * .025)
        life = .25 + rand(seed, i, 12) * .15
        if not 0 < a < life:
            continue
        u = a / life
        x = -62 + rand(seed, i, 13) * 124 - a * 24
        y = -90 + rand(seed, i, 14) * 94 - a * 14
        if -20 < x < 26 and -56 < y < 0:
            x += -26 if x < 0 else 26
        radius = (3 + rand(seed, i, 15) * 3.5) * math.sin(math.pi * u) ** .7 * fade_out
        colors = cyan if stage == 3 and i % 3 == 0 else gold
        _star(p, x, y, radius, colors, clamp((life - a) / .1) * fade_out)


class Sparkles:
    """한 번의 성공 연출을 소유한다. 재발동은 이전 효과를 교체한다."""
    def __init__(self):
        self.effect = None
        self.flip = False

    def trigger(self, stage=2, flip=False):
        from .pico import PicoEffect
        self.close()
        self.flip = flip
        self.effect = PicoEffect('absorbBoost', stage=stage)
        self.effect.prerender()

    def update(self, dt):
        if self.effect is not None:
            self.effect.update(dt)
            if self.effect.done():
                self.close()

    def draw(self, x, y, zoom=1.0):
        if self.effect is not None:
            self.effect.draw(x, y, scale=zoom * 2, flip=self.flip, layer='front')

    def close(self):
        if self.effect is not None:
            self.effect.close()
            self.effect = None
