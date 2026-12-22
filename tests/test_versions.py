"""One version everywhere: pyproject.toml, the plugin's manifest.json, claude_monitor._version and the companion
Claude Code mod (its plugin.json, and the repository's marketplace: the mod's entry and the marketplace metadata).
scripts/package.py checks the same files against a release tag."""

import json
import tomllib
from pathlib import Path

from claude_monitor import __version__

ROOT = Path(__file__).resolve().parents[1]


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def test_versions_agree():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    manifest = load("com.unotakashi.claudemonitor.sdPlugin/manifest.json")
    mod = load("companion/.claude-plugin/plugin.json")
    marketplace = load(".claude-plugin/marketplace.json")
    entries = {p["name"]: p for p in marketplace["plugins"]}
    assert __version__ == project == manifest["Version"] == mod["version"] == entries[mod["name"]]["version"]
    assert marketplace["metadata"]["version"] == project
