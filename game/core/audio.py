"""게임의 효과음 채널과 배경음 재생기를 관리한다."""
import pico2d as p
from pico2d import pico2d as canvas
from sdl2 import sdlmixer

from game.core.music import LevelMusic
from game.core.paths import SOUND_ROOT


MENU_CHANNEL = 0
ABSORB_CHANNEL = 1
STARLIGHT_CHANNEL = 2
STARLIGHT_FADE_TIME = .32
STARLIGHT_RECOVER_TIME = .06


class GameAudio:
    def __init__(self):
        self.music = LevelMusic()
        self._sounds = {}
        self._effects_level = 10000
        self._starlight_gain = None

    def load_sounds(self, absorb_steps):
        if not (canvas.audio_on and sdlmixer.Mix_QuerySpec(None, None, None)):
            return
        cues = ('ui_move', 'ui_confirm', 'ui_back', 'absorb_starlight',
                *(f'absorb_{step}' for step in range(1, absorb_steps + 1)))
        for cue in cues:
            if cue not in self._sounds:
                path = SOUND_ROOT / f'{cue}.wav'
                try:
                    self._sounds[cue] = p.load_wav(str(path))
                except OSError:
                    print(f'효과음을 열 수 없습니다. {path}', flush=True)
        sdlmixer.Mix_ReserveChannels(STARLIGHT_CHANNEL + 1)

    def set_volume(self, *, master, music, effects):
        self._effects_level = master * effects
        self.music.set_volume(round(sdlmixer.MIX_MAX_VOLUME * master * music / 10000))
        if canvas.audio_on and sdlmixer.Mix_QuerySpec(None, None, None):
            sdlmixer.Mix_Volume(-1, self._effects_volume())
            if self._starlight_gain is not None:
                sdlmixer.Mix_Volume(STARLIGHT_CHANNEL, self._effects_volume(self._starlight_gain))

    def _effects_volume(self, gain=1.0):
        return round(sdlmixer.MIX_MAX_VOLUME * self._effects_level * gain / 10000)

    def select_music(self, filename):
        self.music.select(SOUND_ROOT / filename)

    def _play(self, cue, channel, loops=0):
        sound = self._sounds.get(cue)
        if sound is not None:
            return sdlmixer.Mix_PlayChannel(channel, sound.wav, loops)
        return -1

    def play_menu_sound(self, cue):
        self._play(f'ui_{cue}', MENU_CHANNEL)

    def play_absorb_sound(self, step):
        self._play(f'absorb_{step}', ABSORB_CHANNEL)
        self.update_starlight(True, 0.0)

    def update_starlight(self, particles_active, dt):
        """재생 중인 채널의 음량만 조절해 루프 위치를 유지한다."""
        if 'absorb_starlight' not in self._sounds:
            return
        gain = self._starlight_gain
        if gain is None:
            if particles_active:
                sdlmixer.Mix_Volume(STARLIGHT_CHANNEL, self._effects_volume())
                if self._play('absorb_starlight', STARLIGHT_CHANNEL, -1) >= 0:
                    self._starlight_gain = 1.0
            return

        if particles_active:
            next_gain = min(1.0, gain + dt / STARLIGHT_RECOVER_TIME)
        else:
            next_gain = max(0.0, gain - dt / STARLIGHT_FADE_TIME)
        if next_gain <= 1e-9:
            self.stop_starlight()
        elif next_gain != gain:
            self._starlight_gain = next_gain
            volume = self._effects_volume(next_gain)
            if volume != self._effects_volume(gain):
                sdlmixer.Mix_Volume(STARLIGHT_CHANNEL, volume)

    def set_starlight_paused(self, paused):
        if self._starlight_gain is not None:
            (sdlmixer.Mix_Pause if paused else sdlmixer.Mix_Resume)(STARLIGHT_CHANNEL)

    def stop_starlight(self):
        if self._starlight_gain is not None:
            sdlmixer.Mix_HaltChannel(STARLIGHT_CHANNEL)
            self._starlight_gain = None

    def close(self):
        self.music.stop()
        self.stop_starlight()
        if self._sounds:
            sdlmixer.Mix_HaltChannel(MENU_CHANNEL)
            sdlmixer.Mix_HaltChannel(ABSORB_CHANNEL)
            self._sounds.clear()
