"""Installing and removing the status line bridge in a Claude Code configuration folder.

Nothing here runs without the person's consent: the command line shows the plan (`InstallPlan.describe()`) and asks
before `apply()`. Installing:

1. backs up `settings.json` (as `settings.json.claude-monitor-<time>.bak`), if it exists;
2. writes `claude-monitor/bridge.sh`, `claude-monitor/bridge.ps1` and `claude-monitor/bridge.json` (the inbox, the
   status line it replaced; the companion mod reads the inbox from there too);
3. sets `statusLine` to the bridge. A status line command the person had is kept: the bridge passes the JSON on to
   it through a pipe, and its other fields (`padding`, `refreshInterval`, ...) stay.

Removing puts the previous `statusLine` back (or removes the key when there was none), after another backup, and
deletes the bridge's files. A `settings.json` that is not valid JSON is never touched.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..._version import VERSION
from .scripts import SCRIPTS

FOLDER = "claude-monitor"
STATE = "bridge.json"
MARKER = f"{FOLDER}/bridge."  # in the status line command: the path of our bridge script
POSIX = "posix"
POWERSHELL = "powershell"
SHELLS = (POSIX, POWERSHELL)
_UNSAFE_IN_DOUBLE_QUOTES = set('"`$\n\r')


class BridgeError(Exception):
    """The bridge cannot be installed or removed (a broken settings file, an unsafe path)."""


def _posix_quote(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


def _double_quote(text: str) -> str:
    if _UNSAFE_IN_DOUBLE_QUOTES & set(text):
        raise BridgeError(f"cannot use a path with quotes, $, ` or line breaks in a PowerShell command: {text!r}")
    return f'"{text}"'


def status_line_command(config_dir: Path, inbox: str, shell: str, previous: str | None = None) -> str:
    """The status line command that runs the bridge, piping into `previous` when there is one."""
    folder = config_dir / FOLDER
    if shell == POWERSHELL:
        script = _double_quote((folder / "bridge.ps1").as_posix())
        command = (
            "powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass "
            f"-File {script} statusline {_double_quote(inbox)}"
        )
        return f"{command} -Pass | {previous}" if previous else command
    if shell != POSIX:
        raise BridgeError(f"unknown shell {shell!r}")
    command = f"sh {_posix_quote((folder / 'bridge.sh').as_posix())} statusline {_posix_quote(inbox)}"
    return f"{command} --pass | {previous}" if previous else command


def is_ours(status_line: object) -> bool:
    return isinstance(status_line, dict) and MARKER in str(status_line.get("command", "")).replace("\\", "/")


def load_settings(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise BridgeError(f"{path} is not valid JSON; fix it first (nothing was changed): {e}") from e
    if not isinstance(data, dict):
        raise BridgeError(f"{path} does not hold a JSON object; nothing was changed")
    return data


def load_state(config_dir: Path) -> dict | None:
    path = config_dir / FOLDER / STATE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_atomically(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _settings_text(settings: dict) -> str:
    return json.dumps(settings, indent=2, ensure_ascii=False) + "\n"


@dataclass
class InstallPlan:
    config_dir: Path
    inbox: str
    shell: str
    settings: dict  # settings.json after the change
    previous: dict | None  # the status line that is kept (piped into), if any
    backup: Path | None  # where settings.json is copied first (None: there is no settings.json yet)
    warnings: list[str] = field(default_factory=list)

    @property
    def settings_path(self) -> Path:
        return self.config_dir / "settings.json"

    def describe(self) -> list[str]:
        lines = [
            f"Claude Code settings: {self.settings_path}",
            f"  statusLine becomes: {self.settings['statusLine']['command']}",
            f"Bridge files: {self.config_dir / FOLDER} (bridge.sh, bridge.ps1, bridge.json)",
            f"Inbox (where the bridge writes): {self.inbox}",
        ]
        if self.previous:
            lines.append(f"Your status line is kept and runs after the bridge: {self.previous.get('command')}")
        lines.append(f"Backup of settings.json: {self.backup}" if self.backup else "settings.json is new (no backup).")
        return lines + [f"Note: {w}" for w in self.warnings]

    def apply(self) -> None:
        folder = self.config_dir / FOLDER
        if self.backup is not None:
            shutil.copy2(self.settings_path, self.backup)
        for name, text in SCRIPTS.items():
            _write_atomically(folder / name, text)
        state = {
            "format": 1,
            "version": VERSION,
            "inbox": self.inbox,
            "shell": self.shell,
            "previous_status_line": self.previous,
        }
        _write_atomically(folder / STATE, json.dumps(state, indent=2, ensure_ascii=False) + "\n")
        _write_atomically(self.settings_path, _settings_text(self.settings))


def _backup_path(settings_path: Path, stamp: str) -> Path | None:
    return settings_path.with_name(f"settings.json.claude-monitor-{stamp}.bak") if settings_path.exists() else None


def plan_install(config_dir: Path, inbox: str, shell: str, stamp: str) -> InstallPlan:
    """What installing would change; nothing is written until `apply()`."""
    config_dir = Path(config_dir)
    settings_path = config_dir / "settings.json"
    settings = load_settings(settings_path)
    current = settings.get("statusLine")
    if is_ours(current):  # installed before: keep what was replaced then
        state = load_state(config_dir) or {}
        previous = state.get("previous_status_line")
        previous = previous if isinstance(previous, dict) else None
    else:
        previous = current if isinstance(current, dict) and current.get("command") else None
    line = {k: v for k, v in (previous or {}).items() if k not in ("type", "command")}
    command = status_line_command(config_dir, inbox, shell, str(previous["command"]) if previous else None)
    new = dict(settings)
    new["statusLine"] = {"type": "command", "command": command, **line}
    warnings = []
    if settings.get("disableAllHooks") is True:
        warnings.append("disableAllHooks is true in this settings.json: Claude Code runs no custom status line.")
    if current is not None and not isinstance(current, dict):
        warnings.append("the existing statusLine is not an object and is replaced.")
    return InstallPlan(config_dir, inbox, shell, new, previous, _backup_path(settings_path, stamp), warnings)


@dataclass
class UninstallPlan:
    config_dir: Path
    settings: dict | None  # settings.json after the change; None: settings.json is left as it is
    backup: Path | None
    files: list[Path]  # bridge files to delete
    warnings: list[str] = field(default_factory=list)

    @property
    def settings_path(self) -> Path:
        return self.config_dir / "settings.json"

    @property
    def changes_anything(self) -> bool:
        return self.settings is not None or bool(self.files)

    def describe(self) -> list[str]:
        lines = []
        if self.settings is not None:
            restored = self.settings.get("statusLine")
            lines.append(f"Claude Code settings: {self.settings_path}")
            lines.append(f"  statusLine becomes: {restored['command'] if restored else '(removed)'}")
            lines.append(f"Backup of settings.json: {self.backup}")
        lines += [f"Delete: {p}" for p in self.files]
        return lines + [f"Note: {w}" for w in self.warnings]

    def apply(self) -> None:
        if self.settings is not None:
            if self.backup is not None:
                shutil.copy2(self.settings_path, self.backup)
            _write_atomically(self.settings_path, _settings_text(self.settings))
        for path in self.files:
            path.unlink(missing_ok=True)
        folder = self.config_dir / FOLDER
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def plan_uninstall(config_dir: Path, stamp: str) -> UninstallPlan:
    config_dir = Path(config_dir)
    settings_path = config_dir / "settings.json"
    settings = load_settings(settings_path)
    state = load_state(config_dir) or {}
    warnings = []
    new: dict | None = None
    current = settings.get("statusLine")
    if is_ours(current):
        new = dict(settings)
        previous = state.get("previous_status_line")
        if isinstance(previous, dict) and previous.get("command"):
            new["statusLine"] = previous
        else:
            del new["statusLine"]
    elif current is not None:
        warnings.append("statusLine is not the bridge (changed since?); it is left as it is.")
    folder = config_dir / FOLDER
    files = [folder / name for name in (*SCRIPTS, STATE) if (folder / name).exists()]
    backup = _backup_path(settings_path, stamp) if new is not None else None
    return UninstallPlan(config_dir, new, backup, files, warnings)


@dataclass(frozen=True)
class BridgeStatus:
    installed: bool  # statusLine runs our bridge
    inbox: str | None
    command: str | None  # the current status line command
    chained: str | None  # the previous command the bridge pipes into


def inspect(config_dir: Path) -> BridgeStatus:
    config_dir = Path(config_dir)
    settings = load_settings(config_dir / "settings.json")
    current = settings.get("statusLine")
    state = load_state(config_dir) or {}
    previous = state.get("previous_status_line")
    command = str(current.get("command")) if isinstance(current, dict) and current.get("command") else None
    ours = is_ours(current)
    inbox = state.get("inbox") if isinstance(state.get("inbox"), str) else None
    chained = str(previous.get("command")) if ours and isinstance(previous, dict) and previous.get("command") else None
    return BridgeStatus(ours, inbox if ours else None, command, chained)
