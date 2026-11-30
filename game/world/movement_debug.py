"""60프레임 조작 상태와 이동 결과를 기록한다."""
from math import hypot

from game.objects.player import DASH_DURATION


TILE_SIZE = 16
STATUS_INTERVAL = 0.25


class MovementDebug:
    def __init__(self):
        self.reset()

    def reset(self):
        self._jump = None
        self._dash_revision = None
        self._dash_distance = 0.0
        self._status_left = 0.0
        self._sprite_and_body = None

    def before_step(self, player):
        if self._dash_revision != player.state_revision:
            self._finish_dash()
            if player.dash_left == DASH_DURATION / player.speed_multiplier:
                self._dash_revision = player.state_revision
                self._dash_distance = 0.0
        if player.dash_left > 0:
            self._jump = None
        elif player.state == 'JUMP' and player.jump_age == 0:
            self._jump = player.y, player.y

    def after_step(self, player, dt):
        if player.state == 'DEAD':
            self._jump = self._dash_revision = None
        if self._dash_revision is not None:
            self._dash_distance += sum(hypot(dx, dy) for _, dx, dy, _, _ in player.dash_paths)
            if player.dash_left == 0:
                self._finish_dash()
        if self._jump is not None:
            start, peak = self._jump
            peak = max(peak, player.y)
            if player.grounded:
                height = peak - start
                print(f'[조작] jump height={height:.2f}px ({height / TILE_SIZE:.2f}칸) '
                      f'airtime={player.jump_age:.3f}s')
                self._jump = None
            else:
                self._jump = start, peak
        self._status_left -= dt
        if self._status_left <= 1e-9:
            print(f'[조작] on_ground={int(player.grounded)} coyote={player.coyote_left:.3f}s '
                  f'buffer={player.jump_buffer_left:.3f}s vx={player.vx:.2f} vy={player.vy:.2f} '
                  f'jump_held={int(player.jump_held)}')
            self._status_left += STATUS_INTERVAL

    def _finish_dash(self):
        if self._dash_revision is not None:
            distance = self._dash_distance
            print(f'[조작] dash distance={distance:.2f}px ({distance / TILE_SIZE:.2f}칸)')
            self._dash_revision = None

    def report_sprite(self, sprite_size, body, hurtbox):
        dimensions = *sprite_size, body.width, body.height, hurtbox.width, hurtbox.height
        if dimensions != self._sprite_and_body:
            self._sprite_and_body = dimensions
            sw, sh, bw, bh, hw, hh = dimensions
            print(f'[조작] sprite rect={sw:g}×{sh:g}px (투명 여백 포함) '
                  f'body={bw:g}×{bh:g}px hurtbox={hw:g}×{hh:g}px')
