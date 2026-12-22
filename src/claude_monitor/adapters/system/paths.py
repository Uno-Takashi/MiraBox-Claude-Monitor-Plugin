"""Where things are on this system: the plugin's inbox, Claude Code's configuration folder, and WSL's view of the
Windows inbox.

The inbox is the plugin's own folder for incoming readings:

- Windows: `%LOCALAPPDATA%\\ClaudeMonitorStreamDock\\inbox`
- macOS: `~/Library/Application Support/ClaudeMonitorStreamDock/inbox`
- Linux: `$XDG_STATE_HOME/claude-monitor-streamdock/inbox` (Stream Dock has no Linux version; the command line only)
- `CLAUDE_MONITOR_INBOX` overrides all of them (tests, unusual setups).

In WSL the plugin runs on Windows, so the bridges write into the Windows inbox through `/mnt/c/...`: Claude Code in
WSL cannot reach a Windows program at 127.0.0.1 in WSL's default NAT networking, but it can write files there.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path

APP_FOLDER = "ClaudeMonitorStreamDock"
LINUX_FOLDER = "claude-monitor-streamdock"
INBOX_VARIABLE = "CLAUDE_MONITOR_INBOX"

Runner = Callable[[list[str]], bytes]  # runs a command and returns its standard output


def absolute(value: str | os.PathLike) -> Path:
    """A folder from the environment or the command line, absolute (`~` expanded, symbolic links kept): it ends up in
    a status line command that Claude Code runs in each session's own working folder."""
    return Path(os.path.abspath(os.path.expanduser(os.fspath(value))))


def plugin_inbox(platform: str = sys.platform, env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    """The inbox this system's plugin (or command line) reads."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    if env.get(INBOX_VARIABLE):
        return absolute(env[INBOX_VARIABLE])
    if platform == "win32":
        return absolute(Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / APP_FOLDER / "inbox")
    if platform == "darwin":
        return absolute(home / "Library" / "Application Support" / APP_FOLDER / "inbox")
    state = env.get("XDG_STATE_HOME", "")
    if not os.path.isabs(state):  # the XDG specification: a relative value is invalid and ignored
        state = str(home / ".local" / "state")
    return absolute(Path(state) / LINUX_FOLDER / "inbox")


def claude_config_dir(env: Mapping[str, str] | None = None, home: Path | None = None) -> Path:
    """Claude Code's configuration folder: `CLAUDE_CONFIG_DIR`, else `~/.claude` (`%USERPROFILE%\\.claude`)."""
    env = os.environ if env is None else env
    home = Path.home() if home is None else home
    return absolute(env["CLAUDE_CONFIG_DIR"]) if env.get("CLAUDE_CONFIG_DIR") else absolute(home / ".claude")


def in_wsl(env: Mapping[str, str] | None = None, proc_version: Path = Path("/proc/version")) -> bool:
    env = os.environ if env is None else env
    if env.get("WSL_DISTRO_NAME"):
        return True
    try:
        return "microsoft" in proc_version.read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return False


def _run(command: list[str]) -> bytes:
    # cmd.exe complains about a UNC working directory (the WSL file system): start it from the Windows drive
    cwd = "/mnt/c" if os.path.isdir("/mnt/c") else None
    return subprocess.run(command, capture_output=True, timeout=15, cwd=cwd, check=True).stdout


def windows_inbox_from_wsl(run: Runner = _run) -> Path:
    """The Windows plugin's inbox as a WSL path (`/mnt/c/Users/<you>/AppData/Local/ClaudeMonitorStreamDock/inbox`).

    `cmd.exe /u` writes UTF-16 to the pipe, so a user name in any language comes through (its code page would not)."""
    try:
        lines = run(["cmd.exe", "/d", "/u", "/c", "echo %LOCALAPPDATA%"]).decode("utf-16-le").strip().splitlines()
        if not lines or "%" in lines[-1] or not lines[-1].strip():
            raise OSError("Windows did not report %LOCALAPPDATA%")
        windows_path = lines[-1].strip() + "\\" + APP_FOLDER + "\\inbox"
        converted = run(["wslpath", "-u", windows_path]).decode("utf-8").strip()
    except (subprocess.SubprocessError, UnicodeError) as e:
        raise OSError(f"cannot find the Windows inbox from WSL: {e}") from e
    if not converted:
        raise OSError(f"wslpath could not convert {windows_path}")
    return Path(converted)


def git_bash(
    env: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] = shutil.which,
    exists: Callable[[str], bool] = os.path.isfile,
) -> str | None:
    """Git Bash on Windows, where Claude Code runs status line commands when it is installed (else PowerShell)."""
    env = os.environ if env is None else env
    candidates = [env.get("CLAUDE_CODE_GIT_BASH_PATH", "")]
    git = which("git")
    if git:
        folder = Path(git).parent  # ...\Git\cmd\git.exe or ...\Git\bin\git.exe
        candidates += [str(folder.parent / "bin" / "bash.exe"), str(folder / "bash.exe")]
    for base in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        if env.get(base):
            candidates.append(str(Path(env[base]) / "Git" / "bin" / "bash.exe"))
    if env.get("LOCALAPPDATA"):
        candidates.append(str(Path(env["LOCALAPPDATA"]) / "Programs" / "Git" / "bin" / "bash.exe"))
    return next((c for c in candidates if c and exists(c)), None)


def bridge_inbox(
    platform: str = sys.platform,
    env: Mapping[str, str] | None = None,
    home: Path | None = None,
    wsl: Callable[[], bool] = in_wsl,
    from_wsl: Callable[[], Path] = windows_inbox_from_wsl,
) -> Path:
    """The inbox the bridges on this system should write to: the Windows inbox when this is WSL."""
    env = os.environ if env is None else env
    if not env.get(INBOX_VARIABLE) and platform.startswith("linux") and wsl():
        return from_wsl()
    return plugin_inbox(platform, env, home)
