"""Draw the plugin's static images into com.unotakashi.claudemonitor.sdPlugin/static/img.

    uv run python scripts/make_images.py

- plugin.png        144 x 144  plugin icon: the geometric gauge (design/final/plugin.svg), white
- category.png       56 x 56   category icon in the action list (the same gauge)
- icon-usage.png     72 x 72   action icons in the action list: the ring meter (design/final/icon-usage*.svg)
- icon-usagekey.png  72 x 72
- icon-sessions.png  72 x 72   the terminal window (design/final/icon-sessions.svg)
- knob.png          176 x 112  what a usage knob shows before the first reading (adapters/render)
- key-usage.png     144 x 144  what a usage key shows before the first reading
- key-sessions.png  144 x 144  what a sessions key shows before the first reading

The icons are drawn by adapters/render/icons.py from the geometry of the SVGs in design/final/ (the SVG renderer of
the skill's svg-tools.mjs is optional and not used here), so this script reproduces them exactly and CI can check
that the committed PNGs are up to date.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from claude_monitor.adapters import render  # noqa: E402

OUT = ROOT / "com.unotakashi.claudemonitor.sdPlugin" / "static" / "img"


def images() -> dict[str, object]:
    before = render.UsagePicture("5-HOUR", "--", bar=0.0, tone="faded", dim_value=True)
    return {
        "plugin.png": render.icon("plugin", 144),
        "category.png": render.icon("plugin", 56),
        "icon-usage.png": render.icon("usage", 72),
        "icon-usagekey.png": render.icon("usage", 72),
        "icon-sessions.png": render.icon("sessions-idle", 72),
        "knob.png": render.draw_knob(before),
        "key-usage.png": render.draw_key(before),
        "key-sessions.png": render.draw_sessions_key(render.SessionsPicture("off", "--")),
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, img in images().items():
        img.save(OUT / name, optimize=True)
        print(OUT / name)


if __name__ == "__main__":
    main()
