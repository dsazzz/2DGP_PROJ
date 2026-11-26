"""게임 세션의 장면과 공용 설정을 관리한다."""
import json

from pico2d import pico2d as canvas
from sdl2 import sdlmixer

from game.core.camera import Camera
from game.core.display import DEFAULT_VIEW_MODE, VIEW_SIZES, set_fullscreen
from game.core.paths import ART_ROOT, PROJECT_ROOT
from game.menu import Menu
from game.world.level import load_ldtk
from game.world.scene import PlayScene


class GameSession:
    def __init__(self, settings_file=None):
        self.scene = None
        self.settings_file = settings_file or PROJECT_ROOT / '.local/settings.json'
        self.view_mode = DEFAULT_VIEW_MODE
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
                if settings.get('view') in tuple(VIEW_SIZES):
                    self.view_mode = settings['view']
        except (OSError, ValueError):
            pass
        self.menu = Menu()

    def apply_volume(self):
        if canvas.audio_on and sdlmixer.Mix_QuerySpec(None, None, None):
            master = self.volumes['master'] * 128 / 10000
            sdlmixer.Mix_VolumeMusic(round(master * self.volumes['music']))
            sdlmixer.Mix_Volume(-1, round(master * self.volumes['effects']))

    def apply_settings(self):
        if self.fullscreen and not set_fullscreen(True):
            self.fullscreen = False
            self.settings_notice = '1920×1080 전체화면을 사용할 수 없습니다.'
        self.apply_volume()
        self.menu.load_sounds()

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
            self.apply_volume()
        try:
            self.settings_file.parent.mkdir(parents=True, exist_ok=True)
            temp = self.settings_file.with_suffix('.tmp')
            temp.write_text(json.dumps({'view': self.view_mode,
                                       'fullscreen': self.fullscreen, **self.volumes}), encoding='utf8')
            temp.replace(self.settings_file)
        except OSError as exc:
            self.settings_notice = '설정 파일을 저장할 수 없습니다.'
            print(f'Could not save settings: {exc}', flush=True)
        return True

    def apply_view(self):
        if self.scene:
            scene = self.scene
            scene.camera = Camera(scene.bounds, size=VIEW_SIZES[self.view_mode])
            scene.camera.snap(scene.player.x, scene.player.y + scene.player.body_height / 2)
            scene.view.view_mode = self.view_mode
            scene.view.player.zoom = 1.0 if self.view_mode == 'logical_1920' else .5
            scene.view.remember_positions()

    def load_level(self):
        replacement = None
        try:
            replacement = PlayScene(load_ldtk(ART_ROOT / 'levels/gleam.ldtk'))
            replacement.open()
        except (OSError, ValueError, RuntimeError) as exc:
            if replacement:
                replacement.close()
            print(f'Level load failed: {exc}', flush=True)
            return None
        return replacement

    def close(self):
        self.menu.close()
