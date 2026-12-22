"""Installing and removing the status line bridge in a Claude Code configuration folder.

Nothing here runs without the person's consent: the command line shows the plan (`InstallPlan.describe()`) and asks
before `apply()`. Installing:

1. backs up `settings.json` (as `settings.json.claude-monitor-<time>.bak`), if it exists;
2. writes `claude-monitor/bridge.sh`, `claude-monitor/bridge.ps1` and `claude-monitor/bridge.json` (the inbox, the
   status line it replaced; the companion mod reads the inbox from there too);
3. sets `statusLine` to the bridge. A status line command the person had is kept: the bridge passes the JSON on to
   it through a pipe (in a POSIX shell grouped in `{ ...; }`, so a command of several statements gets the input
   too), and the other fields of the status line (`padding`, `refreshInterval`, ...) stay.

Removing puts the previous `statusLine` back (or removes the key when there was none), after another backup, and
deletes the bridge's files. The command passed on is read from the current status line command itself, so an edit
made since installing is kept and a lost `bridge.json` loses nothing. A `settings.json` that is not a JSON object is
never touched, and one that changed between the plan and `apply()` is not overwritten. A symbolic link keeps
pointing at the same file, with its permissions.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import stat
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..._version import VERSION
from .scripts import SCRIPTS

FOLDER = "claude-monitor"
STATE = "bridge.json"
POSIX = "posix"
POWERSHELL = "powershell"
SHELLS = (POSIX, POWERSHELL)
POSIX_PASS = " --pass | "
POWERSHELL_PASS = " -Pass | "
_UNSAFE_IN_DOUBLE_QUOTES = set('"`$\n\r')
_POWERSHELL_UNCHAINABLE = (";", "&&", "||", "|", "\n")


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
        if not previous:
            return command
        if any(token in previous for token in _POWERSHELL_UNCHAINABLE):
            raise BridgeError(
                "your status line command has ;, &&, || or | in it, which PowerShell would not pass the JSON on to as"
                " a whole. Put it into a script file and use that as the status line, or pass --shell posix if Claude"
                f" Code runs Git Bash here. Nothing was changed. The command: {previous!r}"
            )
        return f"{command}{POWERSHELL_PASS}{previous}"
    if shell != POSIX:
        raise BridgeError(f"unknown shell {shell!r}")
    command = f"sh {_posix_quote((folder / 'bridge.sh').as_posix())} statusline {_posix_quote(inbox)}"
    return f"{command}{POSIX_PASS}{{ {previous}\n}}" if previous else command


def chained_command(command: str) -> str | None:
    """The status line command a bridge command passes the JSON on to, read back from the bridge command."""
    for marker in (POSIX_PASS, POWERSHELL_PASS):
        _, found, rest = command.partition(marker)
        if found and rest.strip():
            if marker == POSIX_PASS and rest.startswith("{ ") and rest.endswith("\n}"):
                rest = rest[2:-2]
            return rest
    return None


def _script_paths(config_dir: Path) -> tuple[str, ...]:
    return tuple((Path(config_dir) / FOLDER / name).as_posix() for name in ("bridge.sh", "bridge.ps1"))


def is_ours(status_line: object, config_dir: Path) -> bool:
    """Whether a status line runs the bridge of this configuration folder: its command names one of the folder's
    bridge scripts by its full path, anywhere (also after a hand edit: `bash` for `sh`, a variable in front,
    backslashes). Another program that happens to live in a `claude-monitor` folder elsewhere is not ours."""
    if not isinstance(status_line, dict):
        return False
    command = str(status_line.get("command", ""))
    normalized = command.replace("\\", "/")
    return any(
        path in normalized or path.replace("'", "'\\''") in command  # also as the POSIX quoting writes a quote
        for path in _script_paths(config_dir)
    )


def _mentions_a_bridge(status_line: object) -> bool:
    if not isinstance(status_line, dict):
        return False
    return f"{FOLDER}/bridge." in str(status_line.get("command", "")).replace("\\", "/")


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")  # Notepad and Windows PowerShell write a byte order mark
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as e:
        raise BridgeError(f"cannot read {path}; nothing was changed: {e}") from e


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"the number {text} is out of range (JSON has no infinity)")
    return value


def _no_constant(name: str) -> float:
    raise ValueError(f"{name} is not JSON")


def _parse_settings(path: Path, text: str | None) -> dict:
    if text is None:
        return {}
    try:  # refuse NaN, Infinity and numbers like 1e400: written back they would not be JSON
        data = json.loads(text, parse_float=_finite, parse_constant=_no_constant)
    except ValueError as e:
        raise BridgeError(f"{path} is not valid JSON; fix it first (nothing was changed): {e}") from e
    if not isinstance(data, dict):
        raise BridgeError(f"{path} does not hold a JSON object; nothing was changed")
    return data


def load_settings(path: Path) -> dict:
    return _parse_settings(path, _read_text(path))


def load_state(config_dir: Path) -> dict | None:
    path = config_dir / FOLDER / STATE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _write_atomically(path: Path, text: str) -> None:
    target = Path(os.path.realpath(path))  # through a symbolic link: replace the file it points at
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if target.exists():
            os.chmod(tmp, stat.S_IMODE(target.stat().st_mode))
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def _settings_text(settings: dict) -> str:
    return json.dumps(settings, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _backup(source: Path, wanted: Path) -> Path:
    """Copy `source` to `wanted`, or to `wanted` with -2, -3, ... before .bak when that exists: a backup is never
    overwritten, even by two changes in the same second."""
    data = source.read_bytes()
    for n in range(1, 1000):
        candidate = wanted if n == 1 else wanted.with_name(f"{wanted.name.removesuffix('.bak')}-{n}.bak")
        try:
            with open(candidate, "xb") as f:
                f.write(data)
        except FileExistsError:
            continue
        shutil.copystat(source, candidate)
        return candidate
    raise BridgeError(f"too many backups next to {source}; remove some")


def _extras(status_line: object) -> dict:
    """A status line's fields other than its type and command (padding, refreshInterval, ...)."""
    return (
        {k: v for k, v in status_line.items() if k not in ("type", "command")} if isinstance(status_line, dict) else {}
    )


def _check_unchanged(path: Path, original: str | None) -> None:
    if _read_text(path) != original:
        raise BridgeError(f"{path} changed since the plan was shown; nothing was changed. Run the command again.")


@dataclass
class InstallPlan:
    config_dir: Path
    inbox: str
    shell: str
    settings: dict  # settings.json after the change
    previous: dict | None  # the status line that is kept (piped into), if any
    backup: Path | None  # where settings.json is copied first (None: there is no settings.json yet)
    warnings: list[str] = field(default_factory=list)
    original: str | None = None  # settings.json as the plan read it

    @property
    def settings_path(self) -> Path:
        return self.config_dir / "settings.json"

    def describe(self) -> list[str]:
        lines = [
            f"Claude Code settings: {self.settings_path}",
            f"  statusLine becomes: {self.settings['statusLine']['command']}",
            f"Bridge files: {self.config_dir / FOLDER} (bridge.sh, bridge.ps1, bridge.json)",
            f"Inbox (where the bridge writes): {self.inbox}",
            f"Shell: {self.shell}",
        ]
        if self.previous:
            lines.append(f"Your status line is kept and runs after the bridge: {self.previous.get('command')}")
        lines.append(f"Backup of settings.json: {self.backup}" if self.backup else "settings.json is new (no backup).")
        return lines + [f"Note: {w}" for w in self.warnings]

    def apply(self) -> None:
        _check_unchanged(self.settings_path, self.original)
        folder = self.config_dir / FOLDER
        if self.backup is not None:
            self.backup = _backup(self.settings_path, self.backup)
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


def _recorded_previous(config_dir: Path, current: dict, warnings: list[str]) -> dict | None:
    """The status line the installed bridge passes the JSON on to, as the person has it now."""
    command = chained_command(str(current.get("command", "")))
    state = load_state(config_dir)
    recorded = state.get("previous_status_line") if state else None
    recorded = recorded if isinstance(recorded, dict) and recorded.get("command") else None
    if state is None:
        warnings.append(f"{FOLDER}/{STATE} is missing or broken; the status line passed on was read from statusLine.")
    if command is None:
        return None
    if recorded is not None and recorded["command"] == command:
        return recorded
    if recorded is not None:
        warnings.append("the status line command was edited since the bridge was installed; the edited one is kept.")
    return {"type": "command", "command": command, **_extras(recorded)}


def plan_install(config_dir: Path, inbox: str, shell: str, stamp: str) -> InstallPlan:
    """What installing would change; nothing is written until `apply()`."""
    config_dir = Path(config_dir)
    settings_path = config_dir / "settings.json"
    original = _read_text(settings_path)
    settings = _parse_settings(settings_path, original)
    current = settings.get("statusLine")
    warnings: list[str] = []
    if is_ours(current, config_dir):  # installed before: keep what it passes on to, and the fields as they are now
        previous = _recorded_previous(config_dir, current, warnings)
        extras = _extras(current)
    else:
        previous = current if isinstance(current, dict) and current.get("command") else None
        extras = _extras(previous)
    command = status_line_command(config_dir, inbox, shell, str(previous["command"]) if previous else None)
    new = dict(settings)
    new["statusLine"] = {"type": "command", "command": command, **extras}
    if settings.get("disableAllHooks") is True:
        warnings.append("disableAllHooks is true in this settings.json: Claude Code runs no custom status line.")
    if current is not None and not isinstance(current, dict):
        warnings.append("the existing statusLine is not an object and is replaced.")
    backup = _backup_path(settings_path, stamp)
    return InstallPlan(config_dir, inbox, shell, new, previous, backup, warnings, original)


@dataclass
class UninstallPlan:
    config_dir: Path
    settings: dict | None  # settings.json after the change; None: settings.json is left as it is
    backup: Path | None
    files: list[Path]  # bridge files to delete
    warnings: list[str] = field(default_factory=list)
    original: str | None = None  # settings.json as the plan read it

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
            _check_unchanged(self.settings_path, self.original)
            if self.backup is not None:
                self.backup = _backup(self.settings_path, self.backup)
            _write_atomically(self.settings_path, _settings_text(self.settings))
        for path in self.files:
            path.unlink(missing_ok=True)
        folder = self.config_dir / FOLDER
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def plan_uninstall(config_dir: Path, stamp: str) -> UninstallPlan:
    config_dir = Path(config_dir)
    settings_path = config_dir / "settings.json"
    original = _read_text(settings_path)
    settings = _parse_settings(settings_path, original)
    warnings: list[str] = []
    new: dict | None = None
    current = settings.get("statusLine")
    keep_files = False
    if is_ours(current, config_dir):
        new = dict(settings)
        previous = _recorded_previous(config_dir, current, warnings)
        if previous is not None:
            new["statusLine"] = previous
        else:
            del new["statusLine"]
    elif _mentions_a_bridge(current):  # a bridge, but not in a form found here: do not pull its scripts away
        keep_files = True
        warnings.append(
            "statusLine still runs a claude-monitor bridge script in a form not recognised here; it and the scripts are"
            " left so your status line keeps working. Edit statusLine by hand, then run uninstall again."
        )
    elif current is not None:
        warnings.append("statusLine is not the bridge (changed since?); it is left as it is.")
    folder = config_dir / FOLDER
    files = [] if keep_files else [folder / name for name in (*SCRIPTS, STATE) if (folder / name).exists()]
    backup = _backup_path(settings_path, stamp) if new is not None else None
    return UninstallPlan(config_dir, new, backup, files, warnings, original)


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
    command = str(current.get("command")) if isinstance(current, dict) and current.get("command") else None
    ours = is_ours(current, config_dir)
    inbox = state.get("inbox") if isinstance(state.get("inbox"), str) else None
    chained = chained_command(command) if ours and command else None
    return BridgeStatus(ours, inbox if ours else None, command, chained)
