# Design decisions

Round 1 candidates were made on 2026-12-22, and the user chose from them the same day (see each section). The plugin is
unofficial: no Anthropic or Claude logo, no spark or asterisk shapes, and no terracotta orange anywhere. The
motifs are generic (a gauge, a ring meter, a terminal window).

Sheets are in `docs/design/<sheet>/`: `sheet.png` (rendered with headless Chrome), `sheet.html` (any browser,
real size), `sheet.svg`, and `labels.json` mapping each letter to its source file.

## Icons

Round 1 (monochrome, white on black): `docs/design/icons-round-1/sheet.png`. One row per style family, the same
five subjects in every row:

1. the plugin and category icon (a gauge with a prompt);
2. the usage action (a ring meter with a percent sign);
3. the sessions key while idle (a terminal window with a cursor);
4. the sessions key while working (three dots);
5. the sessions key while a session waits for you (an exclamation mark).

| Letters | Family | Description |
|---|---|---|
| A-E | outline | 8 px strokes, square ends, sharp corners |
| F-J | filled | solid bands and glyphs, heavy frame with a solid title bar |
| K-O | rounded | 11 px strokes, round ends and joins, large corner radii |
| P-T | geometric | 6-7 px strokes, tick marks, segments and squares, square window |
| U-Y | dots | line-and-dot: gauge, ring and prompt drawn as dots |

Parts marked `class="accent"` take the second colour in the colour treatments: the needle, the used part of the
ring, the working dots and the exclamation mark. Every candidate passes
`svg-tools.mjs check design/icons` (no errors, no warnings).

Chosen: **P-T, geometric**, used in white for the plugin, category and action-list icons. The sheet shows each icon
at 144x144 with its 72x72 actions-list size below.

The chosen SVGs are in `design/final/`, named after the images they become: `plugin.svg` and `category.svg` (the
gauge, 144x144 and 56x56), `icon-usage.svg` and `icon-usagekey.svg` (the ring, 72x72), `icon-sessions.svg` (the
window, 72x72) and `key-sessions-idle.svg`, `-busy.svg`, `-waiting.svg` (the sessions key's pictures). The 56x56
category icon keeps the full gauge; it stays legible (`docs/images/icons.png`). The "no data" and "not set up"
pictures of the sessions key are the idle picture in grey (`#5a5a5a`).

The PNGs are drawn by `src/claude_monitor/adapters/render/icons.py` with the same coordinates as these SVGs (Pillow,
supersampled 4x), not exported by `svg-tools.mjs export`: its optional SVG renderer is not installed here, and the
skill's fallback is to redraw the chosen icon with the plugin's Pillow renderer. That also lets the sessions key
colour its marks per theme at run time, and lets CI check the committed PNGs (`scripts/make_images.py`). Compared side
by side with the SVG sheets, the drawings match. If the SVG renderer is installed later, `svg-tools.mjs export` can
replace the static icons with the SVG renders.

Round 2 (colour, provisional family **rounded**, picked only to show the treatments):
`docs/design/colour-round-1/sheet.png`. Columns: mono, flat, duotone, gradient, pastel, neon, off.

| Letters | Icon | Palette |
|---|---|---|
| A-G | plugin | sky: accent `#38bdf8`, second accent `#a78bfa` |
| H-N | usage | sky |
| O-U | sessions, waiting | sky |
| V-AB | plugin | mint: accent `#34d399`, second accent `#22d3ee` |
| AC-AI | usage | mint |
| AJ-AP | sessions, waiting | mint |

These treatments only showed what colour does; the user chose the geometric family in white. The coloured themes
(below) colour the sessions key's marks: in `status` the exclamation mark of a waiting session takes the status
theme's attention blue `#60a5fa` (the working squares stay white); in `accent` both take the sky blue `#38bdf8`.

## Control bar

Mockups at 176x112. The default theme is `mono` (white on black, like Stream Dock's built-in knobs). Colour is
opt-in through a `theme` setting.

- `docs/design/control-bar-round-1-overview/sheet.png`: all four layouts side by side in mono. Columns A, B, C, D
  are layouts A to D; each row is one state.
- `docs/design/control-bar-round-1-a/sheet.png` (and `-b`, `-c`, `-d`): one layout. Columns mono, status, accent;
  each row is one state.

| Layout | Description |
|---|---|
| A "number and bar" | Meter name top left, clock and time until the reset top right, the share used in large type, the state and the other meter on the right, a bar along the bottom with a pace tick: the time already gone in the window. A bar ahead of the tick means using faster than the window allows. Closest to the sibling Pulsar knob |
| B "ring" | A ring meter with the share inside on the left; meter name, state, the time until the reset in large type and the other meter on the right |
| C "two meters" | Title and session activity on top, then the 5-hour and weekly windows as two rows (name, share, bar, time to reset). Turning switches the pair (for example tokens and cost today) |
| D "countdown" | Meter name and share with a thin bar on top, the time until the reset in large type, the state below. Most useful when the limit is reached |

States, one row each, with the sample values in `design/states.json`:

| # | State | Example |
|---|---|---|
| s01 | normal | 5-hour window 42 % used, resets in 2h 41m; weekly 63 % |
| s02 | near limit | 87 %, resets in 1h 12m (warning threshold 80 %) |
| s03 | limit reached / resets in | 100 %, "LIMIT", resets in 38m |
| s04 | another meter (knob turned) | weekly 63 %, resets in 3d 4h |
| s05 | a meter without a window | today: 1.2M tokens, about $4.80 estimated |
| s06 | a session waits for you | normal values plus a badge, "1 WAITING" |
| s07 | offline | last values dimmed, "OFFLINE", 25 minutes old |
| s08 | no data | `--`, "NO DATA" (no reading since the window began) |
| s09 | not configured | `--`, "SET UP" |

Themes:

| Part | mono | status | accent |
|---|---|---|---|
| bar or ring, normal | white | white | `#38bdf8` |
| near limit | white, caption "NEAR LIMIT" | `#f5a623` | `#f5a623` |
| limit reached | white, caption "LIMIT" | `#ef4444` | `#ef4444` |
| session waiting badge | white | `#60a5fa` | `#38bdf8` |
| offline, no data | `#5a5a5a` | `#5a5a5a` | `#5a5a5a` |
| not configured caption | white | `#f5a623` | `#f5a623` |

Notes from looking at the sheets:

- In mono, layouts A, B and D name the near-limit and limit states in text.
- Layout C has no caption space, so its title changes to "NEAR LIMIT" or "LIMIT".
- Layout B's right column is narrow: captions must stay under about 12 characters.

Chosen layout: **A "number and bar"**. Themes offered besides `mono`: **both `status` and `accent`**, selectable
per action.

## Usage key face

`docs/design/key-face-round-1/sheet.png`, 144x144. Each row is one state (s01-s03, s06-s09 above). The six
columns are layout A "ring" (mono, status, accent), then layout B "number and bar" (mono, status, accent).
Sources: `design/key-a.svg`, `design/key-b.svg`, `design/states-key.json`. The 72x72 copies under each tile
come from the sheet tool and do not matter for key faces.

Chosen: **B "number and bar"** (columns D-F).

## As built

`docs/images/` shows the plugin's own pictures, drawn from the simulator's scenarios: `knob-states.png` (layout A,
every state, then status and accent), `key-states.png` (key face B), `sessions-states.png` and `icons.png`. They follow
the chosen mockups; Pillow's built-in font replaces Segoe UI, and long values shrink to fit. The old-reading state
shows its age as the caption ("25 MIN AGO") instead of the mockup's "OFFLINE": the readings are old, not unreachable.

## Regenerating

From the repository root, with `SD` set to the skill's `scripts/svg-tools.mjs`:

```bash
node "$SD" check design/icons
# icon sheet: pass the files in family order (five per row)
files=""; for f in outline filled rounded geometric dots; do files="$files design/icons/plugin/$f.svg design/icons/usage/$f.svg design/icons/sessions/$f-idle.svg design/icons/sessions/$f-busy.svg design/icons/sessions/$f-waiting.svg"; done
node "$SD" sheet --size key --columns 5 --title "Icons round 1" --out docs/design/icons-round-1 $files
# colour treatments (example: one icon, one palette)
node "$SD" treat design/icons/usage/rounded.svg --treatment all --accent "#38bdf8" --accent2 "#a78bfa" --out design/colour/sky
# control-bar mockups, one folder per layout, then one sheet per layout (three theme columns)
for L in a b c d; do node "$SD" mockup design/control-bar-$L.svg --states design/states.json --out design/knob/mockups-$L; node "$SD" sheet --size knob --columns 3 --out docs/design/control-bar-round-1-$L design/knob/mockups-$L; done
# usage key faces
for L in a b; do node "$SD" mockup design/key-$L.svg --states design/states-key.json --out design/key/mockups-$L; done
```

The colour treatments were made from copies named `<palette>-<icon>-rounded.svg`, so the file names in the
sheet say which palette and icon they show. `svg-tools.mjs sheet` writes PNGs only with its optional renderer,
which is not installed here. The PNGs in `docs/design/` were taken from `sheet.html` with headless Chrome on
Windows at the sheet's full size.
