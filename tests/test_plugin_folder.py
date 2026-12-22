"""The plugin folder: the manifest names every controller, its files exist, and it says it is unofficial."""

import json
from pathlib import Path

from PIL import Image

from claude_monitor.adapters.streamdock.actions import ACTIONS

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "com.unotakashi.claudemonitor.sdPlugin"
MANIFEST = json.loads((FOLDER / "manifest.json").read_text(encoding="utf-8"))
SIZES = {"Icon": (144, 144), "CategoryIcon": (56, 56)}


def test_every_action_has_a_controller_and_back():
    suffixes = {a["UUID"].removeprefix("com.unotakashi.claudemonitor.") for a in MANIFEST["Actions"]}
    assert suffixes == set(ACTIONS)


def test_referenced_files_exist_at_the_verified_sizes():
    for key, size in SIZES.items():
        assert Image.open(FOLDER / MANIFEST[key]).size == size
    for action in MANIFEST["Actions"]:
        assert Image.open(FOLDER / action["Icon"]).size == (72, 72)
        state = Image.open(FOLDER / action["States"][0]["Image"]).size
        assert state == ((176, 112) if action["Controllers"] == ["Knob"] else (144, 144))
        assert (FOLDER / action["PropertyInspectorPath"]).is_file()
        assert action["UserTitleEnabled"] is False


def test_it_says_it_is_unofficial_everywhere():
    assert (
        "Unofficial" in MANIFEST["Name"] and "not affiliated with or endorsed by Anthropic" in MANIFEST["Description"]
    )
    for action in MANIFEST["Actions"]:
        assert "unofficial" in action["Name"].lower() and "Unofficial" in action["Tooltip"]
    for page in (FOLDER / "propertyInspector").glob("*.html"):
        assert "not affiliated with or endorsed by Anthropic" in page.read_text(encoding="utf-8")


def test_the_settings_pages_offer_what_the_code_reads():
    usage = (FOLDER / "propertyInspector" / "usage.html").read_text(encoding="utf-8")
    for value in ("five_hour", "seven_day", "context", "today", '"mono"', '"status"', '"accent"', '"80"'):
        assert value in usage
    assert 'data-setting="theme"' in (FOLDER / "propertyInspector" / "sessions.html").read_text(encoding="utf-8")
    assert "assuming one Claude account" in usage  # readings of all sessions are combined
