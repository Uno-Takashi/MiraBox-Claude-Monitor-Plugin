"""Run the built command line on the simulator and on temporary folders: a smoke test of the PyInstaller build.

    uv run python scripts/cli_smoke.py [path/to/claude-monitor[.exe]]

Needs no Claude Code, no Claude account and no network. Fails if the binary does not start, PyInstaller left out a
module, or an exit code is wrong. Every folder it uses is temporary: the bridge is installed into, shown from and
removed from a temporary Claude Code configuration folder (`--config-dir`, and CLAUDE_CONFIG_DIR points there too),
never the real ~/.claude, and the inbox is a temporary folder (`--inbox`, CLAUDE_MONITOR_INBOX). A status line the
person already had is kept by the install and put back by the uninstall: both are checked. The link for dev containers
is made and removed in the same temporary folders (not on Windows, where a link to a folder may need a privilege).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "claude-monitor.exe" if sys.platform == "win32" else "claude-monitor"
VARIABLES = ("CLAUDE_MONITOR_SIMULATOR", "CLAUDE_MONITOR_INBOX", "CLAUDE_CONFIG_DIR")
MINE = {"type": "command", "command": "echo mine", "padding": 1}  # a status line the person already had


def main() -> int:
    exe = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / NAME).resolve()
    if not exe.exists():
        print(f"{exe} not found: build it first (uv run pyinstaller --noconfirm cli.spec)", file=sys.stderr)
        return 2
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    with tempfile.TemporaryDirectory() as tmp:
        # resolved, so every path the checks compare has one spelling whatever the binary prints (macOS hands out
        # /var/... for /private/var/..., Windows may give the 8.3 short form of TEMP)
        return smoke(exe, Path(tmp).resolve(), version)


def smoke(exe: Path, tmp: Path, version: str) -> int:
    config, inbox, readings = tmp / "config", tmp / "inbox", tmp / "readings"
    config.mkdir()
    settings = config / "settings.json"
    settings.write_text(json.dumps({"statusLine": MINE, "theme": "dark"}, indent=2), encoding="utf-8")
    (readings / "statusline").mkdir(parents=True)
    line = {"session_id": "smoke", "rate_limits": {"five_hour": {"used_percentage": 12, "resets_at": 4102444800}}}
    (readings / "statusline" / "linux--smoke.json").write_text(json.dumps(line), encoding="utf-8")
    # Nothing of this machine's setup leaks in; CLAUDE_CONFIG_DIR points at the temporary folder as a second guard.
    base = {k: v for k, v in os.environ.items() if k not in VARIABLES} | {"CLAUDE_CONFIG_DIR": str(config)}

    def run(*args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(exe), *args],
            capture_output=True,
            text=True,
            timeout=120,
            env=base | env,
            stdin=subprocess.DEVNULL,  # not a terminal: a command that would ask refuses instead of waiting
        )

    where = ("--config-dir", str(config))
    checks = [
        ("version", run("--version"), 0),
        ("status (simulator)", run("--simulator", "normal", "status"), 0),
        ("status --json (CLAUDE_MONITOR_SIMULATOR)", run("status", "--json", CLAUDE_MONITOR_SIMULATOR="normal"), 0),
        ("refused simulator", run("--simulator", "nope", "status"), 2),
        ("status --inbox (a status line file)", run("status", "--inbox", str(readings), "--json"), 0),
        ("bridge install without --yes", run("bridge", "install", *where, "--inbox", str(inbox)), 3),
        ("bridge install --yes", run("bridge", "install", *where, "--inbox", str(inbox), "--yes"), 0),
        ("bridge show", run("bridge", "show", *where), 0),
        ("bridge uninstall --yes", run("bridge", "uninstall", *where, "--yes"), 0),
        ("inbox (CLAUDE_MONITOR_INBOX)", run("inbox", CLAUDE_MONITOR_INBOX=str(inbox)), 0),
        ("mod", run("mod", CLAUDE_MONITOR_INBOX=str(inbox)), 0),
        ("devcontainer show", run("devcontainer", "show", *where), 0),
    ]
    if sys.platform != "win32":  # a symbolic link to a folder may need a privilege on Windows
        checks += [
            ("devcontainer link --yes", run("devcontainer", "link", *where, "--inbox", str(inbox), "--yes"), 0),
            ("devcontainer unlink --yes", run("devcontainer", "unlink", *where, "--yes"), 0),
        ]
    failed = False
    for name, result, want in checks:
        ok = result.returncode == want
        failed |= not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {result.returncode} {result.stdout.strip()[:80]!r}")
        if not ok:
            print(result.stderr, file=sys.stderr)
    if failed:
        return 1
    out = {name: result.stdout for name, result, _ in checks}
    assert out["version"].split() == ["claude-monitor", version], out["version"]
    assert "Unofficial" in out["bridge install --yes"] and "42% used" in out["status (simulator)"]
    status = json.loads(out["status --json (CLAUDE_MONITOR_SIMULATOR)"])
    assert status["inbox"] == "simulator" and status["windows"]["five_hour"]["percent"] == 42
    assert status["windows"]["seven_day"]["percent"] == 63 and status["sessions"]["busy"] == 2
    read = json.loads(out["status --inbox (a status line file)"])
    assert read["configured"] and read["windows"]["five_hour"]["percent"] == 12, read
    # Not changed either way: refused as no terminal, or (Windows, where NUL counts as a terminal) no answer
    assert "Nothing was changed." in out["bridge install without --yes"]
    shown = out["bridge show"]
    assert "Bridge installed: yes" in shown and f"Inbox: {inbox.as_posix()}" in shown and "echo mine" in shown, shown
    restored = json.loads(settings.read_text(encoding="utf-8"))
    assert restored == {"statusLine": MINE, "theme": "dark"}, restored  # the person's status line is back
    assert not (config / "claude-monitor").exists() and list(config.glob("settings.json.claude-monitor-*.bak"))
    assert out["inbox (CLAUDE_MONITOR_INBOX)"].strip() == str(inbox)
    assert "claude plugin marketplace add" in out["mod"] and str(inbox) in out["mod"]
    want = "start from WSL" if sys.platform == "win32" else "target=/mnt/claude-monitor-inbox"
    assert want in out["devcontainer show"], out["devcontainer show"]
    if "devcontainer link --yes" in out:
        assert "Done." in out["devcontainer link --yes"] and "Removed." in out["devcontainer unlink --yes"]
        assert not (config / "claude-monitor").exists() and inbox.is_dir()
    print("command line smoke test: OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
