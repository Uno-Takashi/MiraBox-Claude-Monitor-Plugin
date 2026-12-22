"""The system adapters: the clock and where things are (adapters.system)."""

import subprocess
import time
from pathlib import Path

import pytest

from claude_monitor.adapters.system import paths
from claude_monitor.adapters.system.clock import SystemClock

HOME = Path("/home/someone")


def test_the_system_clock():
    clock = SystemClock()
    now = clock.now()
    assert abs(now - time.time()) < 5
    start = clock.day_start(now)
    assert 0 <= now - start < 25 * 3600 and time.localtime(start).tm_hour == 0


def test_the_inbox_on_each_system():
    win = paths.plugin_inbox("win32", {"LOCALAPPDATA": "C:/Users/me/AppData/Local"}, HOME)
    assert win == Path("C:/Users/me/AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert paths.plugin_inbox("win32", {}, HOME) == HOME / "AppData/Local/ClaudeMonitorStreamDock/inbox"
    assert paths.plugin_inbox("darwin", {}, HOME) == HOME / "Library/Application Support/ClaudeMonitorStreamDock/inbox"
    assert paths.plugin_inbox("linux", {}, HOME) == HOME / ".local/state/claude-monitor-streamdock/inbox"
    assert paths.plugin_inbox("linux", {"XDG_STATE_HOME": "/s"}, HOME) == Path("/s/claude-monitor-streamdock/inbox")
    assert paths.plugin_inbox("win32", {"CLAUDE_MONITOR_INBOX": "/x"}, HOME) == Path("/x")
    assert paths.plugin_inbox() == paths.plugin_inbox(env=None, home=None)


def test_claude_config_dir():
    assert paths.claude_config_dir({}, HOME) == HOME / ".claude"
    assert paths.claude_config_dir({"CLAUDE_CONFIG_DIR": "/c"}, HOME) == Path("/c")
    assert isinstance(paths.claude_config_dir(), Path)


def test_wsl_detection(tmp_path):
    version = tmp_path / "version"
    version.write_text("Linux version 6.6.87.2-microsoft-standard-WSL2", encoding="utf-8")
    assert paths.in_wsl({"WSL_DISTRO_NAME": "Ubuntu"}, tmp_path / "none")
    assert paths.in_wsl({}, version)
    version.write_text("Linux version 6.8.0-generic", encoding="utf-8")
    assert not paths.in_wsl({}, version) and not paths.in_wsl({}, tmp_path / "none")
    assert isinstance(paths.in_wsl(), bool)


def test_the_windows_inbox_from_wsl():
    calls = []

    def run(command):
        calls.append(command)
        if command[0] == "cmd.exe":
            return "noise\r\nC:\\Users\\me\\AppData\\Local\r\n"
        return "/mnt/c/Users/me/AppData/Local/ClaudeMonitorStreamDock/inbox\n"

    assert paths.windows_inbox_from_wsl(run) == Path("/mnt/c/Users/me/AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert calls[1] == ["wslpath", "-u", "C:\\Users\\me\\AppData\\Local\\ClaudeMonitorStreamDock\\inbox"]
    with pytest.raises(OSError):
        paths.windows_inbox_from_wsl(lambda c: "%LOCALAPPDATA%\r\n")
    with pytest.raises(OSError):
        paths.windows_inbox_from_wsl(lambda c: "" if c[0] == "wslpath" else "C:\\x")


def test_the_runner(monkeypatch):
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(kwargs, command=command)
        return subprocess.CompletedProcess(command, 0, stdout="out")

    monkeypatch.setattr(paths.subprocess, "run", fake_run)
    assert paths._run(["echo"]) == "out" and seen["timeout"] == 15 and seen["check"]


def test_the_inbox_the_bridges_write_to():
    from_wsl = Path("/mnt/c/Users/me/AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert paths.bridge_inbox("linux", {}, HOME, wsl=lambda: True, from_wsl=lambda: from_wsl) == from_wsl
    plain = paths.bridge_inbox("linux", {}, HOME, wsl=lambda: False)
    assert plain == HOME / ".local/state/claude-monitor-streamdock/inbox"
    env = {"CLAUDE_MONITOR_INBOX": "/given"}
    assert paths.bridge_inbox("linux", env, HOME, wsl=lambda: True) == Path("/given")
    assert paths.bridge_inbox("darwin", {}, HOME, wsl=lambda: True).parts[-3] == "Application Support"
