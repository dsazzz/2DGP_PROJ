"""실시간 연결선과 완성된 문양의 빛을 한 번에 그린다."""

from math import hypot, sin

import sdl2 as s
from game.world.constellation import IGNITION_DELAY, IGNITION_TIME


BACKGROUND = (9, 8, 19)


def _fade(t):
    return max(0.0, min(1.0, t))


def draw_constellation(renderer, puzzle, camera):
    vertices = []
    no_uv = s.SDL_FPoint()
    scale = camera.width / 960
    solved = puzzle.solved_age
    dim = 1 - _fade((solved - .6) / 1.35) if solved is not None else 1
    pulse = .5 + .5 * sin(puzzle.age * 2.3)

    def triangle(a, b, c, color, edge_color=None):
        center = s.SDL_Color(*color)
        edge = s.SDL_Color(*edge_color) if edge_color is not None else center
        for (x, y), tint in zip((a, b, c), (center, edge, edge)):
            point = s.SDL_FPoint(x - camera.x, camera.height - y + camera.y)
            vertices.append(s.SDL_Vertex(point, tint, no_uv))

    def line(a, b, size, color):
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        length = hypot(dx, dy)
        if not length or not color[-1]:
            return
        half = size * scale / (length * 2)
        sx, sy = -dy * half, dx * half
        left, right = (ax + sx, ay + sy), (ax - sx, ay - sy)
        top, bottom = (bx + sx, by + sy), (bx - sx, by - sy)
        triangle(left, right, top, color)
        triangle(right, bottom, top, color)

    def star(x, y, size, color):
        radius = size * scale
        a, b = (x - radius, y), (x + radius, y)
        c, d = (x, y - radius * .78), (x, y + radius * .78)
        line(a, b, 1.25, color)
        line(c, d, 1.25, color)
        r = radius * .24
        triangle((x-r, y), (x, y-r), (x+r, y), color)
        triangle((x-r, y), (x, y+r), (x+r, y), color)

    def halo(x, y, size, opacity):
        radius = size * scale
        rim = ((x, y-radius), (x+radius, y), (x, y+radius), (x-radius, y))
        bright = (248, 173, 78, opacity)
        faded = (248, 173, 78, 0)
        for a, b in zip(rim, rim[1:] + rim[:1]):
            triangle((x, y), a, b, bright, faded)

    for index, (edge, (start, end)) in enumerate(puzzle.links.items()):
        a, b = puzzle.centers[start], puzzle.centers[end]
        if edge in puzzle.traced:
            line(a, b, 8, (202, 119, 32, 34 + round(12 * pulse)))
            line(a, b, 3.5, (249, 174, 64, 128))
            line(a, b, 1.55, (255, 224, 145, 248))
        else:
            line(a, b, 1.2, (96, 115, 151, round((140 + index % 4 * 6) * dim)))

    for index, source in enumerate(puzzle.route):
        x, y = puzzle.centers[source]
        twinkle = .5 + .5 * sin(puzzle.age * 2.1 - index * 1.24)
        size = (10.5 if source is puzzle.start or index == len(puzzle.route) - 1 else 6) + twinkle * 2.3
        if solved is not None:
            halo(x, y, size * 2.0, round(58 + twinkle * 33))
            # 빛이 도착한 별부터 네 갈래 광선이 잠깐 피어난다.
            arrival = IGNITION_DELAY + IGNITION_TIME * index / max(1, len(puzzle.route) - 1)
            flash = max(0.0, 1 - abs((solved - arrival) / .42))
            if flash:
                reach = (12 + 17 * flash) * scale
                for dx, dy in ((reach, 0), (-reach, 0), (0, reach), (0, -reach)):
                    triangle((x + dx, y + dy), (x - dy * .045, y + dx * .045),
                             (x + dy * .045, y - dx * .045), (255, 232, 173, 0),
                             (255, 242, 205, round(215 * flash)))
        star(x, y, size * 1.6, (244, 169, 56, round(45 + 30 * twinkle)))
        star(x, y, size, (255, 234, 178, round(205 + 50 * twinkle)))

    if solved is not None and solved >= IGNITION_DELAY:
        points = [puzzle.centers[source] for source in puzzle.route]
        lengths = [hypot(b[0]-a[0], b[1]-a[1]) for a, b in zip(points, points[1:])]
        head = (solved - IGNITION_DELAY) * sum(lengths) / IGNITION_TIME
        for a, b, length in zip(points, points[1:], lengths):
            start, end = max(0, head - 100), min(length, head)
            if end > start:
                dx, dy = (b[0]-a[0])/length, (b[1]-a[1])/length
                p = (a[0] + dx * start, a[1] + dy * start)
                q = (a[0] + dx * end, a[1] + dy * end)
                line(p, q, 17, (255, 159, 53, 38))
                line(p, q, 3.5, (255, 242, 195, 234))
                if head <= length:
                    star(*q, 12, (255, 248, 222, 255))
            head -= length
        mist = _fade((solved - 1.2) / 1.7)
        for index in range(96):
            x = camera.bounds.left + (index * 359 % 997) / 997 * camera.bounds.width
            y = camera.bounds.bottom + (index * 233 % 887) / 887 * camera.bounds.height
            twinkle = .5 + .5 * sin(puzzle.age * 1.35 + index * 2.39)
            opacity = round((25 + 66 * twinkle) * mist)
            radius = scale * (.75 + index % 4 * .35)
            triangle((x, y + radius), (x - radius, y - radius), (x + radius, y - radius),
                     (202, 213, 249, opacity))
    if vertices:
        s.SDL_RenderGeometry(renderer, None, (s.SDL_Vertex * len(vertices))(*vertices), len(vertices), None, 0)
