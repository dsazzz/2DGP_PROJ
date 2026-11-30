"""Playable world's rendering; never changes gameplay state."""
import ctypes
import json
from math import cos, sin, tau

import pico2d as p
from pico2d import pico2d as canvas
import sdl2 as s

from game.core.camera import Camera
from game.core.collision import AABB
from game.objects.views import (
    AbsorbSourceView, DisappearingPlatformView, JumpPlatformView,
    MovingPlatformView, PlatformView, ElectricView, draw_visual,
)
from game.world.terrain import TerrainView
from game.core.paths import ART_ROOT
from game.objects.player_view import PlayerView
from game.core.rendering import draw_clip
from game.vfx.pico import PicoEffect
from game.vfx.sparkles import AbsorbBurst
from game.vfx.constellation import draw_constellation
from game.core.display import LOGICAL_SIZE, DEFAULT_VIEW_MODE, VIEW_SIZES


class WorldView:
    def __init__(self, scene):
        self.scene = scene
        self.view_mode = DEFAULT_VIEW_MODE
        self._zoom_target = None
        self.images = {}
        self.player = PlayerView(scene.player)
        self.render_camera = Camera(scene.bounds)
        self.remember_positions()
        self.player.preload()
        for stage in (2, 3):
            effect = PicoEffect('absorbBoost', stage=stage)
            effect.prerender()
        orb = self.image('objects/dash-orb-fx.png') if scene.sources else None
        self.absorb_burst = AbsorbBurst() if scene.sources else None
        self.object_views = tuple(AbsorbSourceView(obj, orb, burst=self.absorb_burst) for obj in scene.sources)
        visuals = scene.data['visuals']
        self.object_views += tuple(
            view(obj, visual=visual, images=self.images)
            for key, objects, view in (
                ('moving', scene.moving, MovingPlatformView),
                ('disappearing', scene.disappearing, DisappearingPlatformView),
                ('jump_platforms', scene.jump_platforms, JumpPlatformView),
            ) for obj, visual in zip(objects, visuals[key])
        )
        self.electric_views = tuple(ElectricView(field) for field in (scene.electric, scene.white_electric)
                                    if field.bands)
        for view in self.electric_views:
            view.prerender()
        self.platform_views = tuple(PlatformView(area, visual=visual, images=self.images)
                                    for area, visual in zip(scene.platforms, visuals['platforms']))
        self.platform_views += tuple(PlatformView(area, one_way=True, visual=visual, images=self.images)
                                     for area, visual in zip(scene.one_way, visuals['one_way']))
        self.environment = json.loads((ART_ROOT / 'environment' / 'environment.json').read_text(encoding='utf-8'))
        self.frames = {frame['id']: frame for frame in self.environment['assets']}
        self.tiles = TerrainView(scene.data['tile_layers'])
        try:
            self.tiles.preload()
            if self.absorb_burst is not None:
                self.absorb_burst.preload()
        except Exception:
            self.close()
            raise

    def reset(self):
        self.player.reset()
        self.remember_positions()
        for view in self.object_views:
            if isinstance(view, AbsorbSourceView):
                view.reset()
        for view in self.electric_views:
            view.reset()

    def remember_positions(self):
        """분할 물리 갱신에 들어가기 전, 한 틱의 시작 위치를 보관한다."""
        scene = self.scene
        self.previous_camera = scene.camera.offset
        self.previous_player = scene.player.x, scene.player.y
        self.previous_platform_x = {obj: obj.area.left for obj in scene.moving}

    def _camera_for_frame(self, alpha):
        model = self.scene.camera
        camera = self.render_camera
        camera.width, camera.height = model.width, model.height
        x = model.x + (self.previous_camera[0] - model.x) * (1 - alpha)
        y = model.y + (self.previous_camera[1] - model.y) * (1 - alpha)
        tutorial = self.scene.absorb_tutorial
        if tutorial is not None and tutorial.framing:
            source = tutorial.source.area
            look_ahead = min(source.left - camera.width * .65, model.bounds.right - camera.width)
            x += max(0.0, look_ahead - x) * tutorial.framing
        # 출력 표면의 한 픽셀에 원점을 맞춰 경계 타일도 묶어서 그린다.
        sx, sy = ctypes.c_float(), ctypes.c_float()
        s.SDL_RenderGetScale(canvas.renderer, ctypes.byref(sx), ctypes.byref(sy))
        x, y = round(x * sx.value) / sx.value, round(y * sy.value) / sy.value
        if self.scene.overview_camera is not None:
            camera.place(x, y)
        else:
            camera.x, camera.y = x, y
        return camera

    def update(self, dt):
        scene = self.scene
        for view in self.object_views:
            if isinstance(view, AbsorbSourceView):
                view.update(dt)
        for view in self.electric_views:
            view.update(dt)
        self.player.update(dt, scene.solids,
                           one_way=scene.active_one_way + tuple(obj.area for obj in scene.moving))

    def image(self, name):
        if name not in self.images:
            self.images[name] = p.load_image(str(ART_ROOT / 'environment' / name))
        return self.images[name]

    @staticmethod
    def rect(x, y, width, height, color):
        s.SDL_SetRenderDrawColor(canvas.renderer, *color)
        area = s.SDL_FRect(x, canvas.get_canvas_height() - y - height, width, height)
        s.SDL_RenderFillRectF(canvas.renderer, ctypes.byref(area))

    def asset(self, identifier, x, y, scale=.5, opacity=1):
        frame = self.frames[identifier]
        atlas = self.environment['atlases'][frame['atlas']]
        image = self.image(atlas['image'])
        left, top, width, height = frame['rect']
        anchor_x, anchor_y = frame.get('anchor_px', (width / 2, height))
        image.opacify(opacity)
        try:
            draw_clip(image, left, image.h - top - height, width, height, 0, '',
                      x + (width / 2 - anchor_x) * scale,
                      y + (anchor_y - height / 2) * scale, width * scale, height * scale)
        finally:
            image.opacify(1)

    def terrain(self, camera=None):
        self.tiles.draw(camera or self.scene.camera, self.images)

    def _draw_absorb_focus(self, camera, x, y, tutorial):
        focus = tutorial.focus ** 2 * (3 - 2 * tutorial.focus)
        self.rect(0, 0, camera.width, camera.height, (8, 5, 16, round(142 * focus)))
        for index in range(9):
            angle = index * tau / 9 + tutorial.particle_age * (.8 + .07 * index)
            radius = 29 + 7 * (index % 3)
            px = round(x + cos(angle) * radius)
            py = round(y + sin(angle) * radius * .72)
            size = 2 + index % 2
            self.rect(px - 2, py - 2, size + 4, size + 4, (255, 170, 64, round(37 * focus)))
            self.rect(px, py, size, size, (255, 223, 138, round(190 * focus)))

    def world(self, alpha=1.0, *, arrival=None, camera=None):
        scene = self.scene
        camera = camera if camera is not None else self._camera_for_frame(alpha)
        offset = camera.offset
        viewport = camera.view
        tutorial = scene.absorb_tutorial
        puzzle = scene.constellation
        lit_source = None
        absorb_bursts = []
        s.SDL_SetRenderDrawBlendMode(canvas.renderer, s.SDL_BLENDMODE_BLEND)
        s.SDL_SetRenderDrawColor(canvas.renderer, 16, 13, 26, 255)
        s.SDL_RenderClear(canvas.renderer)
        if puzzle is not None and puzzle.finish_fade == 1.0:
            draw_constellation(canvas.renderer, puzzle, camera)
            return
        if puzzle is not None and puzzle.solved_age is None:
            draw_constellation(canvas.renderer, puzzle, camera)
        self.terrain(camera)
        for view in self.electric_views:
            view.draw(camera)
        for view in self.platform_views:
            bounds = AABB(*view.visual['rect']) if view.visual else view.area
            if viewport.overlaps(bounds):
                view.draw(offset)
        for index, checkpoint in enumerate(scene.data['checkpoints']):
            if checkpoint['terminal'] is None:
                continue
            x, y = camera.to_screen(*checkpoint['terminal'])
            if -64 < x < camera.width + 64:
                if checkpoint.get('visual'):
                    draw_visual(checkpoint['visual'], self.images, offset)
                else:
                    self.asset('terminal', x, y)
                color = (111, 239, 188, 255) if index <= scene.checkpoint else (128, 119, 157, 160)
                self.rect(x - 5, y + 29, 10, 3, color)
        if scene.exit is not None:
            x, y = camera.to_screen(scene.exit.left + scene.exit.width / 2, scene.exit.bottom)
            if -100 < x < camera.width + 100:
                if scene.data.get('exit_visual'):
                    draw_visual(scene.data['exit_visual'], self.images, offset)
                else:
                    self.asset('exit_open', x, y)
        for view in self.object_views:
            obj = getattr(view, 'source', getattr(view, 'platform', None))
            if isinstance(view, AbsorbSourceView) and obj.consumed:
                if view.vanish_left > 0 and viewport.overlaps(view.draw_area):
                    absorb_bursts.append(view)
                continue
            visual = getattr(view, 'visual', None)
            bounds = AABB(*visual['rect']) if visual else obj.area
            draw_offset = offset
            if isinstance(view, MovingPlatformView):
                shift = (self.previous_platform_x[obj] - obj.area.left) * (1 - alpha)
                draw_offset = offset[0] - shift, offset[1]
                bounds = AABB(bounds.left + shift + (obj.area.left - obj.start_area.left if visual else 0),
                              bounds.bottom, bounds.width, bounds.height)
            elif isinstance(view, AbsorbSourceView):
                bounds = view.draw_area
            if viewport.overlaps(bounds):
                if tutorial is not None and tutorial.focus and obj is tutorial.source:
                    lit_source = view
                else:
                    view.draw(draw_offset)
        dx = (self.previous_player[0] - scene.player.x) * (1 - alpha)
        dy = (self.previous_player[1] - scene.player.y) * (1 - alpha)
        if tutorial is not None and tutorial.focus:
            x, y = camera.to_screen(scene.player.x + dx, scene.player.y + dy + scene.player.body_height / 2)
            self._draw_absorb_focus(camera, x, y, tutorial)
            if lit_source is not None:
                lit_source.draw(offset)
        if arrival is None:
            self.player.draw(offset, motion_offset=(dx, dy))
        else:
            run_age, remaining = arrival
            start_x = camera.x - self.player.right_overhang
            shift = (start_x - scene.player.x) * remaining ** 1.3
            self.player.draw(offset, motion_offset=(shift, 0), run_age=run_age)
        for view in absorb_bursts:
            view.draw(offset)
        if puzzle is not None and puzzle.solved_age is not None:
            self.rect(0, 0, camera.width, camera.height, (16, 13, 26, round(255 * puzzle.finish_fade)))
            draw_constellation(canvas.renderer, puzzle, camera)
        if tutorial is not None and tutorial.framing:
            bar_height = 21 * tutorial.framing ** 2 * (3 - 2 * tutorial.framing)
            self.rect(0, 0, camera.width, bar_height, (5, 4, 10, 240))
            self.rect(0, camera.height - bar_height, camera.width, bar_height, (5, 4, 10, 240))
        if scene.movement_debug is not None:
            body = scene.player.body
            hurtbox = scene.player.hurtbox
            for box, color in ((body, (60, 222, 255, 88)), (hurtbox, (255, 156, 68, 125))):
                x, y = camera.to_screen(box.left + dx, box.bottom + dy)
                self.rect(x, y, box.width, box.height, color)
            scene.movement_debug.report_sprite(self.player.sprite_size, body, hurtbox)

    def draw(self, alpha=1.0, *, arrival=None):
        puzzle = self.scene.constellation
        if puzzle is not None:
            model = self.scene.camera
            overview = self.scene.overview_camera
            amount = puzzle.overview
            camera = self.render_camera
            target = overview
            if puzzle.solved_age is not None:
                if not hasattr(self, '_constellation_frame'):
                    xs, ys = zip(*puzzle.centers.values())
                    unit = min(overview.width / 16, overview.height / 9,
                               max((max(xs) - min(xs) + 144) / 16,
                                   (max(ys) - min(ys) + 144) / 9))
                    frame = Camera(model.bounds, size=(16 * unit, 9 * unit))
                    frame.place((min(xs) + max(xs) - frame.width) / 2,
                                (min(ys) + max(ys) - frame.height) / 2)
                    self._constellation_frame = frame
                target = self._constellation_frame
            width = round(model.width + (target.width - model.width) * amount)
            height = round(model.height + (target.height - model.height) * amount)
            s.SDL_RenderSetLogicalSize(canvas.renderer, width, height)
            canvas.canvas_width, canvas.canvas_height = width, height
            if amount:
                camera.width, camera.height = width, height
                camera.place(model.x + (target.x - model.x) * amount,
                             model.y + (target.y - model.y) * amount)
                self.world(alpha, arrival=arrival, camera=camera)
            else:
                self.world(alpha, arrival=arrival)
        elif self.view_mode == 'zoom_half':
            if self._zoom_target is None:
                self._zoom_target = s.SDL_CreateTexture(canvas.renderer, s.SDL_PIXELFORMAT_RGBA8888,
                                                        s.SDL_TEXTUREACCESS_TARGET, 640, 360)
                if not self._zoom_target:
                    raise RuntimeError('Could not create zoom comparison target')
            if s.SDL_SetRenderTarget(canvas.renderer, self._zoom_target) < 0:
                raise RuntimeError('Could not set zoom comparison target')
            s.SDL_RenderSetLogicalSize(canvas.renderer, 640, 360)
            s.SDL_RenderSetScale(canvas.renderer, .5, .5)
            canvas.canvas_width, canvas.canvas_height = 1280, 720
            try:
                self.world(alpha, arrival=arrival)
            finally:
                s.SDL_SetRenderTarget(canvas.renderer, None)
                s.SDL_RenderSetLogicalSize(canvas.renderer, 640, 360)
                canvas.canvas_width, canvas.canvas_height = 640, 360
            s.SDL_RenderCopy(canvas.renderer, self._zoom_target, None, None)
        else:
            width, height = VIEW_SIZES[self.view_mode]
            s.SDL_RenderSetLogicalSize(canvas.renderer, width, height)
            canvas.canvas_width, canvas.canvas_height = width, height
            self.world(alpha, arrival=arrival)
        s.SDL_RenderSetLogicalSize(canvas.renderer, *LOGICAL_SIZE)
        canvas.canvas_width, canvas.canvas_height = LOGICAL_SIZE

    def close(self):
        if self._zoom_target is not None:
            s.SDL_DestroyTexture(self._zoom_target)
            self._zoom_target = None
        self.player.close()
        for view in self.electric_views:
            view.close()
        self.tiles.close()
        if self.absorb_burst is not None:
            self.absorb_burst.close()
        for view in self.object_views + self.platform_views:
            view.close()
        self.images.clear()
