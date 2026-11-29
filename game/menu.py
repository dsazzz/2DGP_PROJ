"""타이틀과 일시정지 화면에서 쓰는 메뉴."""
import ctypes
import os
from pathlib import Path

import numpy as np
import pico2d as p
from pico2d import pico2d as canvas
import sdl2 as s
from sdl2 import sdlmixer, sdlttf

from game.core.display import LOGICAL_SIZE, WINDOW_SIZE
from game.core.paths import ART_ROOT, SOUND_ROOT


SETTINGS = (('fullscreen', '화면 모드'), ('master', '전체 음량'),
            ('music', '배경음'), ('effects', '효과음'))
TITLE_ACTIONS = ('start', 'settings', 'quit')
PAUSE_ITEMS = (('play', '계속하기'), ('restart', '재시작'),
               ('settings', '환경 설정'), ('title', '타이틀로'), ('quit', '게임 종료'))
PAUSE_ACTIONS = tuple(action for action, _ in PAUSE_ITEMS)
TEXT = (246, 246, 246)
SELECTED = (255, 223, 151)
MENU_CHANNEL = 0


def label_glow(surface):
    """문자 투명도를 흐리게 만들어 금빛을 한 번만 굽는다."""
    converted = s.SDL_ConvertSurfaceFormat(surface, s.SDL_PIXELFORMAT_RGBA32, 0)
    if not converted:
        raise RuntimeError(s.SDL_GetError())
    try:
        glyph = converted.contents
        raw = ctypes.string_at(glyph.pixels, glyph.pitch * glyph.h)
        alpha = np.frombuffer(raw, np.uint8).reshape(glyph.h, glyph.pitch)[:, 3:glyph.w * 4:4]
        padding = 10
        alpha = np.pad(alpha, padding)
        offsets = np.arange(-padding, padding + 1)
        kernel = np.exp(-0.5 * (offsets / 3.7) ** 2)
        kernel /= kernel.sum()
        blur = np.apply_along_axis(lambda row: np.convolve(row, kernel, 'same'), 1, alpha)
        blur = np.apply_along_axis(lambda col: np.convolve(col, kernel, 'same'), 0, blur)
    finally:
        s.SDL_FreeSurface(converted)
    height, width = blur.shape
    pixels = np.empty((height, width, 4), dtype=np.uint8)
    pixels[..., :3] = (255, 181, 79)
    pixels[..., 3] = np.rint(blur * .8).astype(np.uint8)
    halo = s.SDL_CreateRGBSurfaceWithFormatFrom(ctypes.c_void_p(pixels.ctypes.data),
                                               width, height, 32, width * 4, s.SDL_PIXELFORMAT_RGBA32)
    if not halo:
        raise RuntimeError(s.SDL_GetError())
    try:
        texture = s.SDL_CreateTextureFromSurface(canvas.renderer, halo)
        if not texture:
            raise RuntimeError(s.SDL_GetError())
        return p.Image(texture)
    finally:
        s.SDL_FreeSurface(halo)


class Menu:
    def __init__(self):
        self.labels = {}
        self.sounds = {}
        self.cursor = None
        self.pause_background = None
        self.reset()

    def reset(self):
        self.selected = 0
        self.settings = False

    def load_sounds(self):
        if not (canvas.audio_on and sdlmixer.Mix_QuerySpec(None, None, None)):
            return
        for cue in ('move', 'confirm', 'back'):
            path = SOUND_ROOT / f'ui_{cue}.wav'
            try:
                self.sounds[cue] = p.load_wav(str(path))
            except OSError:
                print(f'메뉴 효과음을 열 수 없습니다. {path}', flush=True)
        if self.sounds:
            sdlmixer.Mix_ReserveChannels(MENU_CHANNEL + 1)

    def play_sound(self, cue):
        sound = self.sounds.get(cue)
        if sound is not None:
            # 새 입력 소리가 앞선 메뉴 소리를 이어받는다.
            sdlmixer.Mix_PlayChannel(MENU_CHANNEL, sound.wav, 0)

    def handle(self, key, game, *, paused=False):
        actions = PAUSE_ACTIONS if paused else TITLE_ACTIONS
        if key in (s.SDLK_UP, s.SDLK_DOWN):
            count = len(SETTINGS) + 1 if self.settings else len(actions)
            direction = 1 if key == s.SDLK_DOWN else -1
            self.selected = (self.selected + direction) % count
            self.play_sound('move')
        elif self.settings:
            if key == s.SDLK_ESCAPE or (key == s.SDLK_RETURN and self.selected == len(SETTINGS)):
                self.settings, self.selected = False, actions.index('settings')
                self.play_sound('back')
            elif key in (s.SDLK_LEFT, s.SDLK_RIGHT, s.SDLK_RETURN) and self.selected < len(SETTINGS):
                if game.change_setting(SETTINGS[self.selected][0], -1 if key == s.SDLK_LEFT else 1):
                    self.play_sound('confirm' if key == s.SDLK_RETURN else 'move')
        elif key == s.SDLK_ESCAPE:
            if paused:
                self.play_sound('back')
            return 'play' if paused else 'quit'
        elif key == s.SDLK_RETURN:
            action = actions[self.selected]
            if action != 'quit':
                self.play_sound('confirm')
            if action == 'settings':
                self.settings, self.selected = True, 0
            else:
                return action
        return None

    def label(self, text, size, x, y, color, *, font_name='malgunbd.ttf', glow=False,
              centered=False, opacity=1.0):
        key = text, size, color, font_name, glow
        if key not in self.labels:
            path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / font_name
            font = p.load_font(str(path), size)
            try:
                surface = sdlttf.TTF_RenderUTF8_Blended(font.font, text.encode(), s.SDL_Color(*color, 255))
                if not surface:
                    raise RuntimeError(s.SDL_GetError())
                try:
                    texture = s.SDL_CreateTextureFromSurface(canvas.renderer, surface)
                    if not texture:
                        raise RuntimeError(s.SDL_GetError())
                    image = p.Image(texture)
                    self.labels[key] = image, label_glow(surface) if glow else None
                finally:
                    s.SDL_FreeSurface(surface)
            finally:
                sdlttf.TTF_CloseFont(font.font)
        image, halo = self.labels[key]
        center = x if centered else x + image.w / 2
        for texture in (halo, image):
            if texture is not None:
                if opacity == 1.0:
                    texture.draw(center, y)
                else:
                    texture.opacify(opacity)
                    try:
                        texture.draw(center, y)
                    finally:
                        texture.opacify(1)

    def _keycap(self, key, x, y, width, height, opacity, *, active=False):
        renderer = canvas.renderer
        s.SDL_SetRenderDrawBlendMode(renderer, s.SDL_BLENDMODE_BLEND)
        box = s.SDL_FRect(x - width / 2, LOGICAL_SIZE[1] - y - height / 2, width, height)
        s.SDL_SetRenderDrawColor(renderer, 15, 13, 24, round(223 * opacity))
        s.SDL_RenderFillRectF(renderer, ctypes.byref(box))
        color = SELECTED if active else (166, 156, 179)
        s.SDL_SetRenderDrawColor(renderer, *color, round((230 if active else 148) * opacity))
        s.SDL_RenderDrawRectF(renderer, ctypes.byref(box))
        self.label(key, 28 if height >= 40 else 15, x, y, SELECTED if active else TEXT,
                   centered=True, opacity=opacity, glow=active and height >= 40)

    def draw_tutorial_controls(self, amount):
        opacity = amount * amount * (3 - 2 * amount)
        for x, key, action in ((320, '← / →', '이동'), (480, 'SPACE', '점프'), (640, 'SHIFT', '대시')):
            self._keycap(key, x, 67, 72, 26, opacity)
            self.label(action, 15, x, 41, TEXT, centered=True, opacity=opacity)

    def draw_absorb_prompt(self, amount):
        opacity = amount * amount * (3 - 2 * amount)
        x, y = LOGICAL_SIZE[0] / 2, LOGICAL_SIZE[1] * .59 + 6 * opacity
        for key, dx, dy in (('↑', -70, 44), ('←', -114, 0), ('↓', -70, 0), ('→', -26, 0)):
            self._keycap(key, x + dx, y + dy, 39, 40, opacity, active=True)
        self.label('+', 22, x + 8, y, TEXT, centered=True, opacity=opacity)
        self._keycap('SHIFT', x + 78, y, 108, 40, opacity, active=True)
        self.label('흡수 대시', 17, x, y - 32, TEXT, centered=True, opacity=opacity)

    def draw_recovered_jump_prompt(self, amount):
        opacity = amount * amount * (3 - 2 * amount)
        x, y = LOGICAL_SIZE[0] / 2, LOGICAL_SIZE[1] * .61 + 6 * opacity
        self._keycap('→', x - 67, y, 54, 47, opacity, active=True)
        self.label('+', 22, x - 30, y, TEXT, centered=True, opacity=opacity)
        self._keycap('SPACE', x + 37, y, 114, 47, opacity, active=True)
        self.label('흡수로 점프 회복', 17, x, y - 36, TEXT, centered=True, opacity=opacity)

    def draw_cursor(self, x, y):
        if self.cursor is None:
            self.cursor = p.load_image(str(ART_ROOT / 'environment/backgrounds/title-cursor.png'))
        self.cursor.draw(x, y)

    def draw_settings(self, game, *, paused=False):
        name_x, value_x, top, spacing, size = (727, 970, 651, 75, 38) if paused else (126, 370, 551, 59, 32)
        values = {'fullscreen': '전체화면 1920×1080' if game.fullscreen else '창 모드 960×540'}
        values.update({key: f'{value}%' for key, value in game.volumes.items()})
        for i, (key, name) in enumerate(SETTINGS):
            color = SELECTED if self.selected == i else TEXT
            y = top - i * spacing
            self.label(name, size, name_x, y, color)
            self.label(values[key], size, value_x, y, color)
        self.label('돌아가기', size, name_x, top - len(SETTINGS) * spacing,
                   SELECTED if self.selected == len(SETTINGS) else TEXT)
        self.label(game.settings_notice or '↑ ↓ 선택    ← → 변경    Esc 돌아가기',
                   24, 960 if paused else 126, 227 if paused else 151, (202, 198, 190), centered=paused)

    def draw_pause(self, game):
        if self.pause_background is None:
            path = ART_ROOT / 'environment/backgrounds/pause.png'
            self.pause_background = p.load_image(str(path))
        renderer = canvas.renderer
        s.SDL_RenderSetLogicalSize(renderer, *WINDOW_SIZE)
        canvas.canvas_width, canvas.canvas_height = WINDOW_SIZE
        try:
            self.pause_background.draw(960, 540)
            if self.settings:
                self.draw_settings(game, paused=True)
                return
            self.label('PAUSED', 132, 960, 829, TEXT, font_name='georgia.ttf', centered=True)
            for row, (_, caption) in enumerate(PAUSE_ITEMS):
                active = row == self.selected
                y = 651 - row * 75
                self.label(caption, 40, 826, y, SELECTED if active else TEXT, glow=active)
                if active:
                    self.draw_cursor(768, y)
        finally:
            s.SDL_RenderSetLogicalSize(renderer, *LOGICAL_SIZE)
            canvas.canvas_width, canvas.canvas_height = LOGICAL_SIZE

    def close(self):
        if self.sounds:
            sdlmixer.Mix_HaltChannel(MENU_CHANNEL)
            self.sounds.clear()
        self.labels.clear()
        self.cursor = self.pause_background = None
