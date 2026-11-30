"""게임 세션의 장면과 공용 설정을 관리한다."""
import json
import os
from pathlib import Path
import sys

from game.core.audio import GameAudio
from game.core.display import set_fullscreen
from game.core.paths import ART_ROOT, PROJECT_ROOT
from game.menu import Menu
from game.world.constellation import CONSTELLATION_LEVEL
from game.world.level import load_ldtk
from game.world.scene import PlayScene



LEVEL_ORDER = ('Level_0', 'Level_1', 'Level_2', CONSTELLATION_LEVEL)
LEVEL_MUSIC = dict.fromkeys(LEVEL_ORDER, 'Sirens_in_Darkness_Rain_Reduced_V3.wav')
ABSORB_SOUND_STEPS = 4


def settings_path():
    if getattr(sys, 'frozen', False):
        folder = Path(os.environ.get('LOCALAPPDATA') or Path.home())
        return folder / 'Gleam' / 'settings.json'
    return PROJECT_ROOT / '.local/settings.json'


class GameSession:
    def __init__(self, settings_file=None):
        self.scene = None
        self.settings_file = settings_file or settings_path()
        self.fullscreen = False
        self.volumes = {'master': 100, 'music': 100, 'effects': 100}
        self.settings_notice = ''
        try:
            settings = json.loads(self.settings_file.read_text(encoding='utf-8'))
            if isinstance(settings, dict):
                self.fullscreen = settings.get('fullscreen') is True
                for key in self.volumes:
                    value = settings.get(key)
                    if type(value) is int:
                        self.volumes[key] = max(0, min(100, value))
        except (OSError, ValueError):
            pass
        self.menu = Menu()
        self.audio = GameAudio()

    def apply_settings(self):
        if self.fullscreen and not set_fullscreen(True):
            self.fullscreen = False
            self.settings_notice = '1920×1080 전체화면을 사용할 수 없습니다.'
        self.audio.set_volume(**self.volumes)
        self.audio.load_sounds(ABSORB_SOUND_STEPS)

    def play_absorb_sound(self, chain):
        self.audio.play_absorb_sound(min(chain, ABSORB_SOUND_STEPS))

    def change_setting(self, key, direction):
        self.settings_notice = ''
        if key == 'fullscreen':
            if not set_fullscreen(not self.fullscreen):
                self.settings_notice = '화면 모드를 변경할 수 없습니다.'
                return False
            self.fullscreen = not self.fullscreen
        else:
            volume = max(0, min(100, self.volumes[key] + 10 * direction))
            if volume == self.volumes[key]:
                return False
            self.volumes[key] = volume
            self.audio.set_volume(**self.volumes)
        try:
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            temp = self.settings_file.with_suffix('.tmp')
            temp.write_text(json.dumps({'fullscreen': self.fullscreen, **self.volumes}), encoding='utf8')
            temp.replace(self.settings_file)
        except OSError as exc:
            self.settings_notice = '설정 파일을 저장할 수 없습니다.'
            print(f'Could not save settings: {exc}', flush=True)
        return True

    def next_level_identifier(self):
        """현재 레벨 다음에 열 레벨의 이름을 구한다."""
        if self.scene is None:
            return None
        identifier = self.scene.data.get('identifier')
        available = self.scene.data.get('level_identifiers', LEVEL_ORDER)
        for current, following in zip(LEVEL_ORDER, LEVEL_ORDER[1:]):
            if current == identifier:
                return following if following in available else None
        return None

    def play_level_music(self, identifier):
        track = LEVEL_MUSIC.get(identifier)
        if track is not None:
            self.audio.select_music(track)

    def load_level(self, identifier=None):
        replacement = None
        try:
            if identifier is None and self.scene is not None:
                identifier = self.scene.data.get('identifier')
            level_data = load_ldtk(ART_ROOT / 'levels/gleam.ldtk', identifier,
                                   preferred=LEVEL_ORDER[0])
            level_data['right_edge_exit'] = level_data['identifier'] != CONSTELLATION_LEVEL
            replacement = PlayScene(level_data, play_absorb_sound=self.play_absorb_sound)
            replacement.open()
        except (OSError, ValueError, RuntimeError) as exc:
            if replacement:
                replacement.close()
            print(f'Level load failed: {exc}', flush=True)
            return None
        return replacement

    def close(self):
        self.audio.close()
        self.menu.close()
