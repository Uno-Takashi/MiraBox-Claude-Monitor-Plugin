"""The link that lets Claude Code in a dev container write into the plugin's inbox.

A dev container does not see the inbox: in WSL the inbox is the Windows plugin's folder under `/mnt/c`, which a
container does not mount, and its path names the Windows user, so a project cannot mount it by name. `link` makes
`<config>/claude-monitor/inbox` a symbolic link to the inbox: a path that is the same on every machine
(`${localEnv:HOME}/.claude/claude-monitor/inbox`). A project's `devcontainer.json` bind-mounts it at
`/mnt/claude-monitor-inbox` (Docker mounts the folder the link points at) and sets `CLAUDE_MONITOR_INBOX` to that
path, which the companion mod prefers to the inbox in `bridge.json` (`snippet()` prints the lines).

The link is made where the containers start: in WSL (on Windows), on macOS or on Linux; the command line sends
Windows users to WSL. Like the installer, nothing changes before the person has seen the plan and said yes. A folder
that a project's `initializeCommand` made before the link existed (empty, or holding only inbox files that no plugin
reads) is replaced; anything else in the way is left alone.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .installer import FOLDER, BridgeError

LINK = "inbox"
CONTAINER_INBOX = "/mnt/claude-monitor-inbox"
_INBOX_FOLDERS = ("mod", "statusline")
_INBOX_FILES = (".json", ".tmp")


def link_path(config_dir: Path) -> Path:
    return Path(config_dir) / FOLDER / LINK


def _is_link(path: Path) -> bool:
    """A symbolic link or, on Windows, a junction: both point at another folder."""
    return path.is_symlink() or path.is_junction()


@dataclass(frozen=True)
class LinkStatus:
    path: Path
    kind: str  # "missing", "link", "folder" (a plain folder, not a link) or "other"
    target: str | None = None  # where the link points

    @property
    def working(self) -> bool:
        """A link to a folder that exists: a container can mount it."""
        return self.kind == "link" and self.path.is_dir()


def inspect_link(config_dir: Path) -> LinkStatus:
    path = link_path(config_dir)
    if _is_link(path):
        return LinkStatus(path, "link", os.readlink(path).removeprefix("\\\\?\\"))  # Windows answers \\?\C:\...
    if not path.exists():
        return LinkStatus(path, "missing")
    return LinkStatus(path, "folder" if path.is_dir() else "other")


def _leftovers(folder: Path) -> list[Path] | None:
    """The files of a plain folder at the link's place, when it holds nothing but inbox files (`mod/*.json`,
    `statusline/*.json`, `*.tmp`) that a container wrote and no plugin reads; None when it holds anything else."""
    files = []
    for sub in sorted(folder.iterdir()):  # two levels by hand: never into a link, a junction or anything deeper
        if _is_link(sub) or sub.name not in _INBOX_FOLDERS or not sub.is_dir():
            return None
        for path in sorted(sub.iterdir()):
            if _is_link(path) or path.is_dir() or path.suffix not in _INBOX_FILES:
                return None
            files.append(path)
    return files


def _remove_folder(folder: Path, files: list[Path]) -> None:
    for path in files:
        path.unlink(missing_ok=True)
    for name in _INBOX_FOLDERS:
        if (folder / name).is_dir():
            (folder / name).rmdir()
    folder.rmdir()


@dataclass
class LinkPlan:
    status: LinkStatus  # what is at the link's place now
    target: Path  # the inbox the link points at
    leftovers: list[Path] = field(default_factory=list)  # files of a plain folder there, deleted first
    create_target: bool = False  # the inbox does not exist yet (a link to nothing would stop containers starting)

    @property
    def path(self) -> Path:
        return self.status.path

    @property
    def changes_anything(self) -> bool:
        return not (self.status.kind == "link" and self.status.target == str(self.target)) or self.create_target

    def describe(self) -> list[str]:
        lines = [f"Link for dev containers: {self.path}", f"  points at the inbox: {self.target}"]
        if self.status.kind == "link" and self.status.target != str(self.target):
            lines.append(f"  replaces the link to: {self.status.target}")
        if self.status.kind == "folder":
            lines.append(
                f"  replaces the folder there (made by a dev container before the link) and its {len(self.leftovers)}"
                " inbox file(s), which no plugin reads"
            )
        if self.create_target:
            lines.append(f"Create the inbox folder (missing so far): {self.target}")
        return lines

    def apply(self) -> None:
        if inspect_link(self.path.parent.parent) != self.status:
            raise BridgeError(f"{self.path} changed since the plan was shown; nothing was changed. Run it again.")
        if self.create_target:
            self.target.mkdir(parents=True, exist_ok=True)
        if self.status.kind == "folder":
            _remove_folder(self.path, self.leftovers)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{LINK}.{os.getpid()}.tmp")
        temporary.unlink(missing_ok=True)
        os.symlink(self.target, temporary, target_is_directory=True)
        try:
            os.replace(temporary, self.path)  # one step, also over an old link
        except PermissionError:  # Windows does not replace a link to a folder: remove the old one first
            self.path.unlink()
            os.replace(temporary, self.path)


def plan_link(config_dir: Path, inbox: Path) -> LinkPlan:
    """What linking would change; nothing is written until `apply()`."""
    status = inspect_link(config_dir)
    if inbox.as_posix() == CONTAINER_INBOX:
        raise BridgeError(
            f"the inbox is {CONTAINER_INBOX}, the path inside a dev container: run this where the containers are"
            " started (in WSL, or on the Mac or Linux machine), not in a container."
        )
    if not inbox.is_absolute():
        raise BridgeError(f"the inbox {inbox} is not an absolute path.")
    if inbox == status.path or status.path in inbox.parents:
        raise BridgeError(f"the inbox {inbox} is the link itself; give the plugin's inbox with --inbox.")
    if inbox.exists() and not inbox.is_dir():
        raise BridgeError(f"the inbox {inbox} exists and is not a folder.")
    leftovers: list[Path] = []
    if status.kind == "folder":
        found = _leftovers(status.path)
        if found is None:
            raise BridgeError(f"{status.path} is a folder with other things in it; move it away, then run this again.")
        leftovers = found
    elif status.kind == "other":
        raise BridgeError(f"{status.path} exists and is not a link or a folder; move it away, then run this again.")
    return LinkPlan(status, inbox, leftovers, create_target=not inbox.is_dir())


@dataclass
class UnlinkPlan:
    status: LinkStatus

    @property
    def path(self) -> Path:
        return self.status.path

    @property
    def changes_anything(self) -> bool:
        return self.status.kind == "link"

    def describe(self) -> list[str]:
        if self.status.kind == "link":
            return [
                f"Delete the link for dev containers: {self.path} (to {self.status.target})",
                "Note: dev containers that mount it then get an empty folder (their initializeCommand) and report"
                " nothing; the inbox itself stays.",
            ]
        if self.status.kind == "missing":
            return [f"No link for dev containers at {self.path}."]
        return [f"{self.path} is not a link; it is left as it is."]

    def apply(self) -> None:
        if inspect_link(self.path.parent.parent) != self.status:
            raise BridgeError(f"{self.path} changed since the plan was shown; nothing was changed. Run it again.")
        self.path.unlink()
        folder = self.path.parent
        if not any(folder.iterdir()):
            folder.rmdir()


def plan_unlink(config_dir: Path) -> UnlinkPlan:
    return UnlinkPlan(inspect_link(config_dir))


def mount_source(config_dir: Path, home: Path) -> str:
    """The link as a project's devcontainer.json names it: through `${localEnv:HOME}` when it is under the home
    folder (the same text on every machine), else its full path."""
    path = link_path(config_dir)
    try:
        return "${localEnv:HOME}/" + path.relative_to(home).as_posix()
    except ValueError:
        return path.as_posix()


def snippet(config_dir: Path, home: Path) -> list[str]:
    """The lines a project's `.devcontainer/devcontainer.json` needs, as JSON members."""
    source = mount_source(config_dir, home)
    create = json.dumps('mkdir -p "' + source + '"')
    mount = json.dumps(f"source={source},target={CONTAINER_INBOX},type=bind")
    return [
        f'"initializeCommand": {create},',
        f'"mounts": [{mount}],',
        f'"containerEnv": {{"CLAUDE_MONITOR_INBOX": "{CONTAINER_INBOX}"}}',
    ]
