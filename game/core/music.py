"""게임 세션 동안 레벨 배경음의 재생 위치와 전환을 관리한다."""
from pico2d import pico2d as canvas
from sdl2 import sdlmixer


MUSIC_FADE_TIME = 1.5


class LevelMusic:
    def __init__(self):
        self._current = None
        self._pending = None
        self._volume = sdlmixer.MIX_MAX_VOLUME
        self._gain = 1.0

    def select(self, path):
        """같은 곡은 유지하고 새 곡은 로딩이 끝난 뒤 전환한다."""
        if self._current is not None and self._current[0] == path:
            self._discard_pending()
            return
        if self._pending is not None and self._pending[0] == path:
            return
        if not (canvas.audio_on and sdlmixer.Mix_QuerySpec(None, None, None)):
            return

        self._discard_pending()
        track = sdlmixer.Mix_LoadMUS(str(path).encode('utf-8'))
        if not track:
            print(f'배경음을 열 수 없습니다. {path}', flush=True)
            return
        self._pending = path, track
        if self._current is None:
            self._start_pending(fade_in=False)

    def set_volume(self, volume):
        self._volume = volume
        if self._current is not None:
            self._apply_volume()

    def advance(self, dt):
        if self._pending is not None:
            self._set_gain(max(0.0, self._gain - dt / MUSIC_FADE_TIME))
            if self._gain <= 1e-9:
                self._start_pending(fade_in=True)
        elif self._current is not None and self._gain < 1.0:
            self._set_gain(min(1.0, self._gain + dt / MUSIC_FADE_TIME))

    def _set_gain(self, gain):
        if gain != self._gain:
            self._gain = gain
            self._apply_volume()

    def _apply_volume(self):
        sdlmixer.Mix_VolumeMusic(round(self._volume * self._gain))

    def _start_pending(self, *, fade_in):
        path, track = self._pending
        previous = self._current
        self._pending = None
        if previous is not None:
            sdlmixer.Mix_HaltMusic()
        self._gain = 0.0 if fade_in else 1.0
        self._apply_volume()
        if sdlmixer.Mix_PlayMusic(track, -1) == 0:
            self._current = path, track
            if previous is not None:
                sdlmixer.Mix_FreeMusic(previous[1])
            return

        print(f'배경음을 재생할 수 없습니다. {path}', flush=True)
        sdlmixer.Mix_FreeMusic(track)
        if previous is not None and sdlmixer.Mix_PlayMusic(previous[1], -1) == 0:
            return
        if previous is not None:
            sdlmixer.Mix_FreeMusic(previous[1])
        self._current = None

    def _discard_pending(self):
        if self._pending is not None:
            sdlmixer.Mix_FreeMusic(self._pending[1])
            self._pending = None

    def stop(self):
        self._discard_pending()
        if self._current is not None:
            sdlmixer.Mix_HaltMusic()
            sdlmixer.Mix_FreeMusic(self._current[1])
            self._current = None
        self._gain = 1.0
