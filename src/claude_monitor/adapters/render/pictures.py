"""The pictures the plugin shows (docs/design.md), drawn at 4x and scaled down for smooth edges.

- knob: one N4 Pro control-bar segment, 176 x 112, layout A "number and bar": the meter's name, a clock and the time
  until the window resets, the share in large type, a caption (the state) and a detail (the other window), a bar
  with a tick for the time already gone in the window (the pace)
- usage key: a key face, 144 x 144, layout B "number and bar": the same, stacked
- sessions key: a key face with the sessions icon (idle, busy, waiting) and a caption ("2 BUSY", "1 WAITING")

The input is a plain view model (`UsagePicture`, `SessionsPicture`): strings and numbers, no domain objects. Text
uses Pillow's built-in font (no system font needed); positions are the SVG mockups' baselines.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

from .icons import Pen, draw_sessions
from .themes import Theme, theme

S = 4
KNOB_SIZE = (176, 112)
KEY_SIZE = (144, 144)


@dataclass(frozen=True)
class UsagePicture:
    """What a usage knob segment or key face shows."""

    label: str  # the meter: "5-HOUR", "WEEKLY", "CONTEXT", "TODAY", "USAGE"
    value: str  # "42%", "~$4.80", "--"
    caption: str = ""  # "USED", "NEAR LIMIT", "LIMIT", "1 WAITING", "NO DATA", "SET UP", "25 MIN AGO"
    detail: str = ""  # the other window ("WEEK 63%"), or the session count
    reset: str = ""  # time until the window resets ("2h 41m"); "" for none
    bar: float | None = None  # share of the bar to fill, 0 to 1; None: no bar
    pace: float | None = None  # where the pace tick goes, 0 to 1; None: no tick
    tone: str = "normal"  # normal, near, limit, setup, faded: the colour of the caption and the bar
    dim_value: bool = False  # the value is old or missing: drawn grey
    attention: bool = False  # a session waits for the person: badge and caption in the attention colour
    theme: str = "mono"


@dataclass(frozen=True)
class SessionsPicture:
    """What the sessions key shows."""

    state: str  # idle, busy, waiting, off
    caption: str  # "2 BUSY", "1 WAITING", "IDLE", "NO DATA", "SET UP"
    attention: bool = False  # the caption in the attention colour
    theme: str = "mono"


def _font(size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size * S)


class _Canvas:
    def __init__(self, size: tuple[int, int], colours: Theme):
        self.size = size
        self.t = colours
        self.img = Image.new("RGBA", (size[0] * S, size[1] * S), colours.background)
        self.d = ImageDraw.Draw(self.img)

    def width_of(self, text: str, size: float) -> float:
        return self.d.textlength(text, font=_font(size)) / S

    def text(self, x: float, baseline: float, text: str, size: float, fill, anchor: str = "ls") -> None:
        if text:
            self.d.text((x * S, baseline * S), text, font=_font(size), fill=fill, anchor=anchor)

    def fitted(self, x: float, baseline: float, text: str, size: float, max_width: float, fill, low: float) -> None:
        """Text shrunk (down to `low`) until it fits `max_width`, then cut with '..'."""
        s = size
        while s > low and self.width_of(text, s) > max_width:
            s -= 0.5
        while len(text) > 2 and self.width_of(text, s) > max_width:
            text = text[:-3] + ".."
        self.text(x, baseline, text, s, fill)

    def rect(self, x0: float, y0: float, x1: float, y1: float, fill, radius: float = 0) -> None:
        box = [x0 * S, y0 * S, x1 * S, y1 * S]
        if radius:
            self.d.rounded_rectangle(box, radius=radius * S, fill=fill)
        else:
            self.d.rectangle(box, fill=fill)

    def bar(self, x: float, y: float, w: float, h: float, p: UsagePicture) -> None:
        self.rect(x, y, x + w, y + h, self.t.track, h / 2)
        if p.bar:
            span = max(h, w * min(1.0, max(0.0, p.bar)))
            self.rect(x, y, x + span, y + h, self.t.tone(p.tone), h / 2)

    def pace(self, x: float, w: float, y0: float, y1: float, width: float, p: UsagePicture) -> None:
        if p.pace is not None:
            cx = x + w * min(1.0, max(0.0, p.pace))
            self.rect(cx - width / 2, y0, cx + width / 2, y1, self.t.text)

    def clock(self, cx: float, cy: float, r: float, fill) -> None:
        w = round(1.6 * S)
        self.d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], outline=fill, width=w)
        self.d.line([cx * S, (cy - 3) * S, cx * S, (cy + 0.5) * S, (cx + 2.5) * S, (cy + 0.5) * S], fill=fill, width=w)

    def badge(self, cx: float, cy: float, r: float, fill) -> None:
        self.d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], fill=fill)
        self.rect(cx - 1, cy - r * 0.62, cx + 1, cy + r * 0.2, self.t.background)
        self.rect(cx - 1, cy + r * 0.42, cx + 1, cy + r * 0.75, self.t.background)

    def done(self) -> Image.Image:
        return self.img.resize(self.size, Image.LANCZOS).convert("RGB")


def _caption_colour(c: _Canvas, p: UsagePicture):
    return c.t.attention if p.attention else c.t.tone(p.tone)


def draw_knob(p: UsagePicture) -> Image.Image:
    c = _Canvas(KNOB_SIZE, theme(p.theme))
    t = c.t
    if p.reset:
        right_start = 160 - c.width_of(p.reset, 14)
        c.text(160, 33, p.reset, 14, t.text, "rs")
        c.clock(right_start - 9, 28, 5.5, t.text)
        label_room = right_start - 18 - 22
    else:
        label_room = 142
    c.fitted(18, 33, p.label, 15, label_room, t.text, 11)
    right = max(c.width_of(p.caption, 12), c.width_of(p.detail, 13))
    caption_colour = _caption_colour(c, p)
    c.text(160, 60, p.caption, 12, caption_colour, "rs")
    c.text(160, 76, p.detail, 13, t.text, "rs")
    if p.attention and p.caption:
        c.badge(160 - c.width_of(p.caption, 12) - 9, 56, 6, t.attention)
        right += 18
    value_colour = t.faded if p.dim_value else t.text
    c.fitted(17, 76, p.value, 30, max(40.0, 160 - right - 10 - 17), value_colour, 18)
    if p.bar is not None:
        c.bar(18, 90, 140, 6, p)
        c.pace(18, 140, 86, 100, 2, p)
    return c.done()


def draw_key(p: UsagePicture) -> Image.Image:
    c = _Canvas(KEY_SIZE, theme(p.theme))
    t = c.t
    label_room = 116
    if p.reset:
        c.text(130, 28, p.reset, 13, t.text, "rs")
        label_room = 130 - c.width_of(p.reset, 13) - 14 - 6
    c.fitted(14, 28, p.label, 15, label_room, t.text, 10)
    value_colour = t.faded if p.dim_value else t.text
    c.fitted(13, 80, p.value, 36, 117, value_colour, 20)
    caption = p.caption or p.detail
    c.fitted(14, 104, caption, 13, 116, _caption_colour(c, p) if p.caption else t.text, 10)
    if p.bar is not None:
        c.bar(14, 116, 116, 7, p)
        c.pace(14, 116, 112, 127, 2.4, p)
    return c.done()


def draw_sessions_key(p: SessionsPicture) -> Image.Image:
    c = _Canvas(KEY_SIZE, theme(p.theme))
    t = c.t
    off = p.state == "off"
    fg = t.faded if off else t.text
    accent = t.faded if off else (t.attention if p.state == "waiting" else t.busy)
    pen = Pen(c.img, 0.75, dx=18, dy=0)
    draw_sessions(pen, "idle" if off else p.state, fg, accent)
    colour = t.attention if p.attention else (t.faded if off else t.text)
    size = 15
    while size > 10 and c.width_of(p.caption, size) > 128:
        size -= 0.5
    c.text(72, 122, p.caption, size, colour, "ms")
    return c.done()


def data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
