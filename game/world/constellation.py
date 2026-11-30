"""별을 한 번씩 잇는 Level_3 퍼즐과 전환 시간."""
import math

from game.core.collision import first_contact_time
from game.objects.player import DASH_DURATION, DASH_SPEED


CONSTELLATION_LEVEL = 'Level_3'
IGNITION_DELAY = 1.15
IGNITION_TIME = 4.5
FINALE_TIME = IGNITION_DELAY + IGNITION_TIME + 2.6
ABSORB_SLOW_SCALE = .3
ABSORB_APPROACH_TIME = .06


def heading(dx, dy):
    return (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)


class Constellation:
    def __init__(self, sources, spawn):
        self.sources = sources
        self.centers = {source: (source.area.left + source.area.width / 2,
                                 source.area.bottom + source.area.height / 2)
                        for source in sources}
        self.neighbors = {source: {} for source in sources}
        max_length = DASH_SPEED * DASH_DURATION
        for source, (x, y) in self.centers.items():
            for target in sorted(sources, key=lambda other: math.dist(self.centers[other], (x, y))):
                tx, ty = self.centers[target]
                dx, dy = tx - x, ty - y
                length = math.hypot(dx, dy)
                if 0 < length <= max_length and (dx == 0 or dy == 0 or abs(dx) == abs(dy)):
                    # 같은 방향의 먼 별은 중간 별을 건너뛰지 않는다.
                    self.neighbors[source].setdefault(heading(dx, dy), target)
        if not sources:
            raise ValueError('Level_3에 출발 흡수원이 필요하다.')
        self.start = min(sources, key=lambda source: (self.centers[source][0],
                                                      math.dist(self.centers[source], spawn)))
        self.links = {frozenset((a, b)): (a, b) for a, targets in self.neighbors.items()
                      for b in targets.values()}
        self.reset()

    def reset(self):
        self.route = []
        self.traced = set()
        self.candidates = (self.start,)
        self.observing = False
        self.zoom_age = 0.0
        self.solved_age = None
        self.age = 0.0

    def absorb(self, source, direction):
        if self.route:
            self.traced.add(frozenset((self.route[-1], source)))
        self.route.append(source)
        if len(self.route) == len(self.sources):
            self.solved_age = 0.0
            self.candidates = ()
            return
        target = self.neighbors[source].get(direction)
        self.candidates = (target,) if target is not None and not target.consumed else ()

    def turn_delay(self, player, source):
        """선입력은 대시가 별 중심에 가장 가까워지는 순간에 꺾는다."""
        vx, vy = player.dash_vx, player.dash_vy
        speed_squared = vx * vx + vy * vy
        if not speed_squared or not player.dash_left:
            return 0.0
        x, y = self.centers[source]
        along = (x - player.x) * vx + (y - player.y - player.body_height / 2) * vy
        return max(0.0, min(along / speed_squared, player.dash_left - 1e-7))

    def advance(self, dt):
        self.age += dt
        if self.solved_age is not None:
            self.solved_age += dt
        step = dt / .85
        self.zoom_age = max(0.0, min(1.0, self.zoom_age + (step if self.observing else -step)))

    def time_scale(self, player):
        """다음 별에 실제 대시로 접근하는 마지막 구간만 늦춘다."""
        if self.observing or self.zoom_age > 0:
            return 0.0
        if player.state == 'DEAD' or player.dash_left <= 0:
            return 1.0
        horizon = min(ABSORB_APPROACH_TIME, player.dash_left)
        hit = first_contact_time(player.body, player.dash_vx * horizon,
                                 player.dash_vy * horizon,
                                 (node.area for node in self.candidates if not node.consumed))
        return ABSORB_SLOW_SCALE if hit is not None else 1.0

    @property
    def overview(self):
        return self.zoom_age ** 2 * (3 - 2 * self.zoom_age)

    @property
    def finish_fade(self):
        return min(1.0, max(0.0, ((self.solved_age or 0) - .4) / 1.2))
