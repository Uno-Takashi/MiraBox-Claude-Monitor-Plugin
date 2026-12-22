"""The smoke scripts of the frozen binaries (scripts/cli_smoke.py): how they call the binary, without one."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("cli_smoke", ROOT / "scripts" / "cli_smoke.py")
cli_smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli_smoke)


@pytest.mark.skipif(sys.platform == "win32", reason="symbolic links need privileges on Windows")
def test_the_smoke_folder_is_resolved(tmp_path, monkeypatch):
    """macOS hands out /var/... for /private/var/..., Windows may give an 8.3 TEMP path: the smoke test works on the
    folder's real path, so every path it compares has one spelling whatever the binary prints."""
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "link"))
    binary = tmp_path / "claude-monitor"
    binary.write_bytes(b"not run")
    seen = {}
    monkeypatch.setattr(cli_smoke, "smoke", lambda exe, tmp, version: seen.setdefault("tmp", tmp) and 0)
    monkeypatch.setattr(sys, "argv", ["cli_smoke.py", str(binary)])
    assert cli_smoke.main() == 0
    assert seen["tmp"] == seen["tmp"].resolve() and str(real) in str(seen["tmp"])


def test_a_missing_binary_is_reported(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["cli_smoke.py", str(tmp_path / "nothing")])
    assert cli_smoke.main() == 2 and "not found" in capsys.readouterr().err
