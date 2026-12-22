"""The pictures (adapters.render): sizes, every state and theme, determinism, fitting long values, the icons."""

import base64
import io

import pytest
from PIL import Image

from claude_monitor.adapters import render
from claude_monitor.adapters.render import icons, themes
from claude_monitor.adapters.render.pictures import SessionsPicture, UsagePicture

STATES = [
    UsagePicture("5-HOUR", "42%", "USED", "WEEK 63%", "2h 41m", bar=0.42, pace=0.46),
    UsagePicture("5-HOUR", "87%", "NEAR LIMIT", "WEEK 71%", "1h 12m", bar=0.87, pace=0.76, tone="near"),
    UsagePicture("5-HOUR", "100%", "LIMIT", "WEEK 74%", "38m", bar=1.0, pace=0.87, tone="limit"),
    UsagePicture("TODAY", "~$4.80", "EST. COST", "4 SESSIONS"),
    UsagePicture("5-HOUR", "42%", "1 WAITING", "WEEK 63%", "2h 41m", bar=0.42, pace=0.5, attention=True),
    UsagePicture("5-HOUR", "42%", "25 MIN AGO", "WEEK 63%", "2h 16m", bar=0.42, tone="faded", dim_value=True),
    UsagePicture("5-HOUR", "--", "NO DATA", bar=0.0, tone="faded", dim_value=True),
    UsagePicture("5-HOUR", "--", "SET UP", tone="setup", dim_value=True),
]


@pytest.mark.parametrize("theme", ["mono", "status", "accent", "unknown"])
@pytest.mark.parametrize("picture", STATES, ids=lambda p: p.caption)
def test_every_state_and_theme_draws_at_the_device_sizes(picture, theme):
    p = UsagePicture(**{**picture.__dict__, "theme": theme})
    assert render.draw_knob(p).size == render.KNOB_SIZE == (176, 112)
    assert render.draw_key(p).size == render.KEY_SIZE == (144, 144)


@pytest.mark.parametrize("state", ["idle", "busy", "waiting", "off"])
@pytest.mark.parametrize("theme", ["mono", "status", "accent"])
def test_the_sessions_key(state, theme):
    img = render.draw_sessions_key(SessionsPicture(state, "1 WAITING", attention=state == "waiting", theme=theme))
    assert img.size == (144, 144) and img.mode == "RGB"


def test_pictures_are_deterministic_and_change_with_the_view():
    a = render.data_url(render.draw_knob(STATES[0]))
    assert a == render.data_url(render.draw_knob(STATES[0]))
    assert a != render.data_url(render.draw_knob(STATES[1]))
    assert a.startswith("data:image/png;base64,")
    img = Image.open(io.BytesIO(base64.b64decode(a.split(",", 1)[1])))
    assert img.format == "PNG" and img.size == (176, 112)


def test_the_status_theme_colours_the_bar_and_mono_does_not():
    near = STATES[1]
    pixel = (60, 93)  # inside the bar
    mono = render.draw_knob(near).getpixel(pixel)
    status = render.draw_knob(UsagePicture(**{**near.__dict__, "theme": "status"})).getpixel(pixel)
    assert mono == (255, 255, 255) and status == themes.AMBER[:3]


def test_long_values_and_labels_are_fitted():
    long = UsagePicture("A VERY LONG METER NAME", "~$123456789", "SOME CAPTION", "DETAIL", "23h 59m", bar=0.5)
    assert render.draw_knob(long).size == (176, 112) and render.draw_key(long).size == (144, 144)
    wide = SessionsPicture("busy", "12345 BUSY 67890 WAITING")
    assert render.draw_sessions_key(wide).size == (144, 144)


def test_themes():
    assert themes.theme("accent") is themes.ACCENT and themes.theme(None) is themes.MONO
    assert themes.MONO.tone("near") == themes.WHITE and themes.STATUS.tone("limit") == themes.RED
    assert themes.STATUS.tone("anything else") == themes.WHITE


@pytest.mark.parametrize("name", ["plugin", "usage", "sessions-idle", "sessions-busy", "sessions-waiting"])
def test_icons(name):
    img = render.icon(name, 72)
    assert img.size == (72, 72) and img.getbbox() is not None  # something drawn
    assert img.getpixel((0, 0))[3] == 0  # transparent margin


def test_unknown_icon():
    with pytest.raises(ValueError):
        render.icon("logo", 72)
    with pytest.raises(ValueError):
        render.icon("sessions-sleeping", 72)


def test_stroke_outline():
    assert len(icons.stroke_outline([(0, 0), (10, 0)], 2)) == 4
    square = icons.stroke_outline([(0, 0), (10, 0)], 2, square=True)
    assert min(x for x, _ in square) == -1 and max(x for x, _ in square) == 11
    mitre = icons.stroke_outline([(0, 0), (10, 0), (10, 10)], 2)
    assert (11.0, -1.0) in [(round(x, 6), round(y, 6)) for x, y in mitre]
    straight = icons.stroke_outline([(0, 0), (5, 0), (10, 0)], 2)  # parallel segments: no intersection
    assert len(straight) == 6
    assert icons._intersect((0, 0), (1, 0), (0, 1), (1, 0)) is None
