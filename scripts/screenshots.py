"""Render the documentation images into docs/images from the plugin's own drawing code and the simulator.

    uv run python scripts/screenshots.py

- knob-states.png      control-bar segments (2x): every state, in mono (the default), then status and accent
- key-states.png       usage key faces (2x): the same states
- sessions-states.png  sessions key faces (2x): idle, working, waiting, acknowledged, no data, set up
- icons.png            the plugin, category and action icons

The pictures come from the simulator's scenarios through the presenter, at a fixed time, so they are reproducible.
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claude_monitor.adapters import render  # noqa: E402
from claude_monitor.adapters.simulator.scenarios import FixedClock, SimulatedInbox  # noqa: E402
from claude_monitor.adapters.streamdock import presenter  # noqa: E402
from claude_monitor.application import snapshot  # noqa: E402

OUT = ROOT / "docs" / "images"
SCALE = 2
GAP = 24
CAPTION = 28
BACKGROUND = (24, 24, 28, 255)
CLOCK = FixedClock()


def snap(scenario: str, acknowledged: bool = False):
    s = snapshot.read(SimulatedInbox(scenario, CLOCK), CLOCK)
    seen = s.sessions.waiting_keys if acknowledged else frozenset()
    return snapshot.Snapshot(**{**s.__dict__, "acknowledged": seen})


# (scenario, settings, caption)
USAGE = [
    ("normal", {}, "5-hour window"),
    ("near-limit", {}, "Near the limit"),
    ("limit", {}, "Limit reached"),
    ("normal", {"meter": "seven_day"}, "Weekly (turned)"),
    ("normal", {"meter": "context"}, "Context"),
    ("normal", {"meter": "today"}, "Today's cost (est.)"),
    ("waiting", {}, "A session waits"),
    ("stale", {}, "Old reading"),
    ("empty", {}, "No data yet"),
    ("not-configured", {}, "Not set up"),
]
SESSIONS = [
    ("normal", False, "Working"),
    ("waiting", False, "Waiting for you"),
    ("waiting", True, "Acknowledged"),
    ("empty", False, "No data"),
    ("not-configured", False, "Not set up"),
]


def caption(d: ImageDraw.ImageDraw, x: float, y: float, width: float, text: str) -> None:
    font = ImageFont.load_default(size=13 * SCALE)
    tw = d.textlength(text, font=font)
    d.text((x + (width - tw) / 2, y), text, font=font, fill=(200, 200, 205, 255))


def sheet(size: tuple[int, int], rows: list[list[tuple[Image.Image, str]]], name: str) -> None:
    w, h = size[0] * SCALE, size[1] * SCALE
    columns = max(len(r) for r in rows)
    row_height = h + CAPTION * SCALE
    img = Image.new("RGBA", (GAP + columns * (w + GAP), GAP + len(rows) * (row_height + GAP // 2)), BACKGROUND)
    d = ImageDraw.Draw(img)
    for j, row in enumerate(rows):
        y = GAP + j * (row_height + GAP // 2)
        for i, (tile, text) in enumerate(row):
            x = GAP + i * (w + GAP)
            img.alpha_composite(tile.convert("RGBA").resize((w, h), Image.LANCZOS), (x, y))
            caption(d, x, y + h + 8, w, text)
    img.save(OUT / name, optimize=True)


def usage_rows(draw, per_row: int) -> list[list[tuple[Image.Image, str]]]:
    tiles = [(draw(presenter.usage_picture(snap(s), settings)), text) for s, settings, text in USAGE]
    rows = [tiles[i : i + per_row] for i in range(0, len(tiles), per_row)]
    for theme in ("status", "accent"):
        picks = [USAGE[i] for i in (0, 1, 2, 6)]
        rows.append(
            [(draw(presenter.usage_picture(snap(s), {**st, "theme": theme})), f"{t} ({theme})") for s, st, t in picks]
        )
    return rows


def sessions_rows() -> list[list[tuple[Image.Image, str]]]:
    rows = []
    for theme in ("mono", "status", "accent"):
        row = []
        for scenario, acknowledged, text in SESSIONS:
            picture = presenter.sessions_picture(snap(scenario, acknowledged), {"theme": theme})
            row.append((render.draw_sessions_key(picture), text if theme == "mono" else f"{text} ({theme})"))
        rows.append(row)
    return rows


def icons() -> None:
    folder = ROOT / "com.unotakashi.claudemonitor.sdPlugin" / "static" / "img"
    names = ["plugin.png", "category.png", "icon-usage.png", "icon-usagekey.png", "icon-sessions.png"]
    tiles = [Image.open(folder / n).convert("RGBA") for n in names]
    img = Image.new("RGBA", (GAP + sum(t.width + GAP for t in tiles), GAP * 2 + 144), BACKGROUND)
    x = GAP
    for t in tiles:
        img.alpha_composite(t, (x, GAP + (144 - t.height) // 2))
        x += t.width + GAP
    img.save(OUT / "icons.png", optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sheet(render.KNOB_SIZE, usage_rows(render.draw_knob, 5), "knob-states.png")
    sheet(render.KEY_SIZE, usage_rows(render.draw_key, 5), "key-states.png")
    sheet(render.KEY_SIZE, sessions_rows(), "sessions-states.png")
    icons()
    print(f"wrote docs images to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
