"""The colour themes (docs/design.md): `mono` (white on black, the default, like Stream Dock's built-in knobs),
`status` (amber near the limit, red at the limit, blue for a session that waits) and `accent` (sky blue bars)."""

from __future__ import annotations

from dataclasses import dataclass

RGBA = tuple[int, int, int, int]

BLACK: RGBA = (0, 0, 0, 255)
WHITE: RGBA = (255, 255, 255, 255)
GREY: RGBA = (90, 90, 90, 255)  # offline, no data
TRACK: RGBA = (60, 60, 60, 255)  # the empty part of a bar
AMBER: RGBA = (245, 166, 35, 255)  # #f5a623
RED: RGBA = (239, 68, 68, 255)  # #ef4444
BLUE: RGBA = (96, 165, 250, 255)  # #60a5fa
SKY: RGBA = (56, 189, 248, 255)  # #38bdf8
SKY_TRACK: RGBA = (23, 50, 74, 255)  # #17324a


@dataclass(frozen=True)
class Theme:
    name: str
    normal: RGBA  # a bar in the normal state
    near: RGBA
    limit: RGBA
    attention: RGBA  # a session waits for the person
    setup: RGBA  # "SET UP"
    busy: RGBA  # the working dots of the sessions key
    track: RGBA = TRACK
    background: RGBA = BLACK
    text: RGBA = WHITE
    faded: RGBA = GREY

    def tone(self, name: str) -> RGBA:
        return {
            "normal": self.normal,
            "near": self.near,
            "limit": self.limit,
            "attention": self.attention,
            "setup": self.setup,
            "faded": self.faded,
        }.get(name, self.text)


MONO = Theme("mono", normal=WHITE, near=WHITE, limit=WHITE, attention=WHITE, setup=WHITE, busy=WHITE)
STATUS = Theme("status", normal=WHITE, near=AMBER, limit=RED, attention=BLUE, setup=AMBER, busy=WHITE)
ACCENT = Theme("accent", normal=SKY, near=AMBER, limit=RED, attention=SKY, setup=AMBER, busy=SKY, track=SKY_TRACK)
THEMES = {t.name: t for t in (MONO, STATUS, ACCENT)}


def theme(name: str | None) -> Theme:
    return THEMES.get(name or "", MONO)
