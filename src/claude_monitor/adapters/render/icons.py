"""The chosen icons (the "geometric" family of docs/design.md), drawn with Pillow from the same geometry as the SVG
sources in design/final/: coordinates are the SVGs' (a 144 x 144 view box), scaled to the picture's size.

- `plugin`: a gauge of tick marks, a needle and a hub, over a prompt (`>_`)
- `usage`: a ring of twelve segments, the used ones filled, around a percent sign
- `sessions`: a terminal window: `idle` (a cursor), `busy` (three squares), `waiting` (an exclamation mark)

Parts that take the second colour (the SVGs' `class="accent"`): the needle and hub, the filled segments, the
squares and the exclamation mark.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from PIL import Image, ImageDraw

from .themes import RGBA, WHITE

S = 4  # supersampling
Point = tuple[float, float]


def polar(cx: float, cy: float, r: float, degrees: float) -> Point:
    """A point at `degrees` clockwise from twelve o'clock (the SVGs' convention)."""
    a = math.radians(degrees)
    return cx + r * math.sin(a), cy - r * math.cos(a)


def _intersect(p: Point, d: Point, q: Point, e: Point) -> Point | None:
    cross = d[0] * e[1] - d[1] * e[0]
    if abs(cross) < 1e-9:
        return None
    t = ((q[0] - p[0]) * e[1] - (q[1] - p[1]) * e[0]) / cross
    return p[0] + t * d[0], p[1] + t * d[1]


def stroke_outline(points: Sequence[Point], width: float, closed: bool = False, square: bool = False) -> list[Point]:
    """The outline of a stroked polyline with mitre joins (butt or square ends), like an SVG stroke."""
    pts = list(points)
    n = len(pts)
    half = width / 2
    segments = n if closed else n - 1
    dirs, normals = [], []
    for i in range(segments):
        (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
        length = math.hypot(x1 - x0, y1 - y0) or 1.0
        d = ((x1 - x0) / length, (y1 - y0) / length)
        dirs.append(d)
        normals.append((-d[1] * half, d[0] * half))

    def side(sign: int) -> list[Point]:
        out: list[Point] = []
        for i in range(n):
            if not closed and i == 0:
                nx, ny = normals[0]
                x, y = pts[0]
                if square:
                    x, y = x - dirs[0][0] * half, y - dirs[0][1] * half
                out.append((x + sign * nx, y + sign * ny))
            elif not closed and i == n - 1:
                nx, ny = normals[-1]
                x, y = pts[-1]
                if square:
                    x, y = x + dirs[-1][0] * half, y + dirs[-1][1] * half
                out.append((x + sign * nx, y + sign * ny))
            else:
                a, b = (i - 1) % segments, i % segments
                pa = (pts[i][0] + sign * normals[a][0], pts[i][1] + sign * normals[a][1])
                pb = (pts[i][0] + sign * normals[b][0], pts[i][1] + sign * normals[b][1])
                hit = _intersect(pa, dirs[a], pb, dirs[b])
                out.append(hit if hit is not None else pa)
        return out

    left, right = side(1), side(-1)
    if closed:
        return left  # the caller fills the outer ring and clears the inner one
    return left + right[::-1]


class Pen:
    """Draws in view-box coordinates onto a supersampled image."""

    def __init__(self, img: Image.Image, scale: float, dx: float = 0, dy: float = 0):
        self.d = ImageDraw.Draw(img)
        self.k = scale * S
        self.dx, self.dy = dx * S, dy * S

    def _xy(self, pts: Sequence[Point]) -> list[tuple[float, float]]:
        return [(self.dx + x * self.k, self.dy + y * self.k) for x, y in pts]

    def polygon(self, pts: Sequence[Point], fill: RGBA) -> None:
        self.d.polygon(self._xy(pts), fill=fill)

    def line(self, pts: Sequence[Point], width: float, fill: RGBA, square: bool = False) -> None:
        self.polygon(stroke_outline(pts, width, square=square), fill)

    def rect(self, x: float, y: float, w: float, h: float, fill: RGBA) -> None:
        self.polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], fill)

    def rect_outline(self, x: float, y: float, w: float, h: float, width: float, fill: RGBA) -> None:
        """A rectangle stroked on its outline, centred like an SVG stroke."""
        half = width / 2
        x0, y0, x1, y1 = x - half, y - half, x + w + half, y + h + half
        self.rect(x0, y0, x1 - x0, width, fill)
        self.rect(x0, y1 - width, x1 - x0, width, fill)
        self.rect(x0, y0, width, y1 - y0, fill)
        self.rect(x1 - width, y0, width, y1 - y0, fill)


def _area(pts: Sequence[Point]) -> float:
    """The polygon's area (shoelace formula), whatever its orientation."""
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, [*pts[1:], pts[0]], strict=True))) / 2


def _arc(cx: float, cy: float, r: float, a0: float, a1: float, steps: int) -> list[Point]:
    return [polar(cx, cy, r, a0 + (a1 - a0) * i / steps) for i in range(steps + 1)]


def _sector(cx: float, cy: float, ro: float, ri: float, a0: float, a1: float) -> list[Point]:
    steps = max(2, int(abs(a1 - a0) / 2))
    return _arc(cx, cy, ro, a0, a1, steps) + _arc(cx, cy, ri, a1, a0, steps)


def draw_plugin(pen: Pen, fg: RGBA, accent: RGBA) -> None:
    cx, cy, r = 72, 66, 46
    for i in range(9):
        a = -120 + i * 30
        pen.line([polar(cx, cy, r - 10, a), polar(cx, cy, r + 4, a)], 7, fg)
    pen.line([(58, 104), (68, 112), (58, 120)], 6, fg)
    pen.line([(72, 120), (88, 120)], 6, fg)
    tip, left, right = polar(cx, cy, 32, 40), polar(cx, cy, 6, -50), polar(cx, cy, 6, 130)
    pen.polygon([left, tip, right], accent)
    pen.rect(cx - 7, cy - 7, 14, 14, accent)


def draw_usage(pen: Pen, fg: RGBA, accent: RGBA, used_until: float = 252) -> None:
    cx, cy, ro, ri = 72, 72, 54, 42
    for i in range(12):
        a0, a1 = i * 30 + 4, (i + 1) * 30 - 4
        if a1 <= used_until:
            pen.polygon(_sector(cx, cy, ro, ri, a0, a1), accent)
        else:  # an outlined segment: fill the outer edge of the stroke, then clear inside its inner edge
            outline = _sector(cx, cy, ro, ri, a0, a1)
            one, other = stroke_outline(outline, 6, closed=True), stroke_outline(outline[::-1], 6, closed=True)
            outer, inner = (one, other) if _area(one) > _area(other) else (other, one)
            pen.polygon(outer, fg)
            pen.polygon(inner, (0, 0, 0, 0))
    pen.rect_outline(55, 54, 12, 12, 6, fg)
    pen.rect_outline(77, 78, 12, 12, 6, fg)
    pen.line([(88, 52), (56, 92)], 6, fg)


SESSION_STATES = ("idle", "busy", "waiting")


def draw_sessions(pen: Pen, state: str, fg: RGBA, accent: RGBA) -> None:
    pen.rect(16, 26, 112, 20, fg)  # the title bar
    pen.rect_outline(19, 29, 106, 86, 6, fg)  # the window
    pen.line([(19, 46), (125, 46)], 6, fg)
    pen.line([(36, 64), (50, 77), (36, 90)], 6, fg, square=True)  # the prompt
    if state == "busy":
        for x in (60, 79, 98):
            pen.rect(x, 78, 12, 12, accent)
    elif state == "waiting":
        pen.rect(87.5, 58, 9, 22, accent)
        pen.rect(86, 88, 12, 12, accent)
    else:
        pen.line([(60, 92), (82, 92)], 6, fg, square=True)  # the cursor


def icon(name: str, size: int, fg: RGBA = WHITE, accent: RGBA = WHITE, background=(0, 0, 0, 0)) -> Image.Image:
    """One icon, `size` x `size`, on `background` (transparent by default). `name`: plugin, usage, or
    sessions-idle / sessions-busy / sessions-waiting."""
    img = Image.new("RGBA", (size * S, size * S), background)
    pen = Pen(img, size / 144)
    if name == "plugin":
        draw_plugin(pen, fg, accent)
    elif name == "usage":
        draw_usage(pen, fg, accent)
    elif name.startswith("sessions-") and name[9:] in SESSION_STATES:
        draw_sessions(pen, name[9:], fg, accent)
    else:
        raise ValueError(f"unknown icon {name!r}")
    return img.resize((size, size), Image.LANCZOS)
