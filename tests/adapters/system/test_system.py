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
    a = paths.absolute  # every inbox is absolute (here, on Linux, a Windows path counts as relative)
    win = paths.plugin_inbox("win32", {"LOCALAPPDATA": "C:/Users/me/AppData/Local"}, HOME)
    assert win == a("C:/Users/me/AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert paths.plugin_inbox("win32", {}, HOME) == a(HOME / "AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert paths.plugin_inbox("darwin", {}, HOME) == a(
        HOME / "Library/Application Support/ClaudeMonitorStreamDock/inbox"
    )
    assert paths.plugin_inbox("linux", {}, HOME) == a(HOME / ".local/state/claude-monitor-streamdock/inbox")
    assert paths.plugin_inbox("linux", {"XDG_STATE_HOME": "/s"}, HOME) == a("/s/claude-monitor-streamdock/inbox")
    assert paths.plugin_inbox("win32", {"CLAUDE_MONITOR_INBOX": "/x"}, HOME) == a("/x")
    assert paths.plugin_inbox() == paths.plugin_inbox(env=None, home=None)


def test_claude_config_dir():
    assert paths.claude_config_dir({}, HOME) == paths.absolute(HOME / ".claude")
    assert paths.claude_config_dir({"CLAUDE_CONFIG_DIR": "/c"}, HOME) == paths.absolute("/c")


def test_a_relative_xdg_state_home_or_localappdata_never_makes_a_relative_inbox(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    home = tmp_path / "home"
    assert (
        paths.plugin_inbox("linux", {"XDG_STATE_HOME": "state"}, home)
        == home / ".local/state/claude-monitor-streamdock/inbox"
    )
    assert (
        paths.plugin_inbox("win32", {"LOCALAPPDATA": "local"}, home) == tmp_path / "local/ClaudeMonitorStreamDock/inbox"
    )
    assert paths.plugin_inbox("darwin", {}, Path("rel-home")).is_absolute()


def test_relative_folders_from_the_environment_become_absolute(tmp_path, monkeypatch):
    """Claude Code runs the status line in each session's folder: a relative path there finds nothing."""
    monkeypatch.chdir(tmp_path)
    assert paths.claude_config_dir({"CLAUDE_CONFIG_DIR": "cfg"}, HOME) == tmp_path / "cfg"
    assert paths.plugin_inbox("linux", {"CLAUDE_MONITOR_INBOX": "inbox"}, HOME) == tmp_path / "inbox"
    assert paths.absolute("~/x") == Path.home() / "x"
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
            return "noise\r\nC:\\Users\\山田\\AppData\\Local\r\n".encode("utf-16-le")
        return "/mnt/c/Users/山田/AppData/Local/ClaudeMonitorStreamDock/inbox\n".encode()

    assert paths.windows_inbox_from_wsl(run) == Path("/mnt/c/Users/山田/AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert calls[0] == ["cmd.exe", "/d", "/u", "/c", "echo %LOCALAPPDATA%"]
    assert calls[1] == ["wslpath", "-u", "C:\\Users\\山田\\AppData\\Local\\ClaudeMonitorStreamDock\\inbox"]
    with pytest.raises(OSError):
        paths.windows_inbox_from_wsl(lambda c: "%LOCALAPPDATA%\r\n".encode("utf-16-le"))
    with pytest.raises(OSError):
        paths.windows_inbox_from_wsl(lambda c: b"" if c[0] == "wslpath" else "C:\\x".encode("utf-16-le"))


@pytest.mark.parametrize(
    "error", [subprocess.CalledProcessError(1, "wslpath"), subprocess.TimeoutExpired("cmd.exe", 15), "bad bytes"]
)
def test_the_windows_inbox_lookup_fails_as_an_os_error(error):
    def run(command):
        if error == "bad bytes":
            return b"\xff\xfe\x00" if command[0] == "wslpath" else "C:\\x".encode("utf-16-le")
        raise error

    with pytest.raises(OSError, match="cannot find the Windows inbox"):
        paths.windows_inbox_from_wsl(run)


def test_git_bash():
    files = {
        "C:/Program Files/Git/bin/bash.exe",
        "D:/tools/bash.exe",
        "C:/Users/me/AppData/Local/Programs/Git/bin/bash.exe",
    }
    exists = lambda path: Path(path).as_posix() in files  # noqa: E731 - Windows spells them with backslashes
    assert (
        paths.git_bash({"CLAUDE_CODE_GIT_BASH_PATH": "D:/tools/bash.exe"}, lambda n: None, exists)
        == "D:/tools/bash.exe"
    )
    from_git = paths.git_bash({}, lambda n: "C:/Program Files/Git/cmd/git.exe", exists)
    assert Path(from_git) == Path("C:/Program Files/Git/bin/bash.exe")
    assert Path(paths.git_bash({"ProgramFiles": "C:/Program Files"}, lambda n: None, exists)) == Path(
        "C:/Program Files/Git/bin/bash.exe"
    )
    user = paths.git_bash({"LOCALAPPDATA": "C:/Users/me/AppData/Local"}, lambda n: None, exists)
    assert Path(user) == Path("C:/Users/me/AppData/Local/Programs/Git/bin/bash.exe")
    assert paths.git_bash({}, lambda n: None, exists) is None
    assert paths.git_bash() is None or isinstance(paths.git_bash(), str)


def test_the_runner(monkeypatch):
    seen = {}

    def fake_run(command, **kwargs):
        seen.update(kwargs, command=command)
        return subprocess.CompletedProcess(command, 0, stdout=b"out")

    monkeypatch.setattr(paths.subprocess, "run", fake_run)
    assert paths._run(["echo"]) == b"out" and seen["timeout"] == 15 and seen["check"] and "text" not in seen


def test_the_inbox_the_bridges_write_to():
    from_wsl = Path("/mnt/c/Users/me/AppData/Local/ClaudeMonitorStreamDock/inbox")
    assert paths.bridge_inbox("linux", {}, HOME, wsl=lambda: True, from_wsl=lambda: from_wsl) == from_wsl
    plain = paths.bridge_inbox("linux", {}, HOME, wsl=lambda: False)
    assert plain == paths.absolute(HOME / ".local/state/claude-monitor-streamdock/inbox")
    env = {"CLAUDE_MONITOR_INBOX": "/given"}
    assert paths.bridge_inbox("linux", env, HOME, wsl=lambda: True) == paths.absolute("/given")
    assert paths.bridge_inbox("darwin", {}, HOME, wsl=lambda: True).parts[-3] == "Application Support"
