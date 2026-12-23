"""`claude-monitor`: the command line. A second composition root: the same snapshot as the plugin, and the installer
of the status line bridge (which asks before it changes anything).

    claude-monitor status [--inbox DIR] [--json]       what the plugin would show now
    claude-monitor inbox                                the folder the bridges on this system write to
    claude-monitor bridge show [--config-dir DIR]       whether the status line bridge is installed
    claude-monitor bridge install [--config-dir DIR] [--inbox DIR] [--shell posix|powershell] [--yes]
    claude-monitor bridge uninstall [--config-dir DIR] [--yes]
    claude-monitor mod                                  how to install the companion Claude Code mod
    claude-monitor devcontainer show [--config-dir DIR] the link for dev containers, and the lines a project needs
    claude-monitor devcontainer link [--config-dir DIR] [--inbox DIR] [--yes]
    claude-monitor devcontainer unlink [--config-dir DIR] [--yes]
    claude-monitor --version

`--simulator SCENARIO` (or CLAUDE_MONITOR_SIMULATOR) makes `status` read a simulated inbox.

Exit codes: 0 done, 1 error (a broken settings file, an unsafe path), 2 usage, 3 not confirmed (nothing changed).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from ..._version import VERSION
from ...application import snapshot
from ...application.snapshot import Snapshot
from ...domain import meters, text
from ...domain.readings import FIVE_HOUR, SEVEN_DAY
from ...sources import SIMULATOR_VARIABLE, SimulatorSetting, default_inbox, scenario_from
from ..bridge import devcontainer, installer
from ..inbox.files import FileInbox
from ..simulator.scenarios import SCENARIOS
from ..system import paths
from ..system.clock import SystemClock

PROG = "claude-monitor"
EXIT_ERROR, EXIT_USAGE, EXIT_NOT_CONFIRMED = 1, 2, 3
MARKETPLACE = "Uno-Takashi/MiraBox-Claude-Monitor-Plugin"
MOD_PLUGIN = "streamdock-usage-bridge@claude-monitor-unofficial"
NOTICE = "Claude Monitor (Unofficial) - not affiliated with or endorsed by Anthropic."


def _window_line(snap: Snapshot, kind: str) -> str:
    seen = snap.windows.get(kind)
    name = meters.LABELS[kind]
    if seen is None:
        return f"{name:<8} --"
    w = seen.window
    left = w.seconds_left(snap.now)
    resets = "" if left is None else f", resets in {text.duration(left)}"
    age = f" (read {text.age(snap.now - seen.captured_at).lower()})" if seen.stale(snap.now) else ""
    return f"{name:<8} {text.percent(w.percent)} used{resets}{age}"


def describe(snap: Snapshot) -> list[str]:
    if not snap.configured and not snap.has_readings:
        return [f"No inbox at {snap.location}: install the bridge (claude-monitor bridge install) or the mod."]
    lines = [_window_line(snap, FIVE_HOUR), _window_line(snap, SEVEN_DAY)]
    ctx = snap.context
    if ctx is not None and ctx.context_percent is not None:
        model = f" ({ctx.model})" if ctx.model else ""
        lines.append(f"{'CONTEXT':<8} {text.percent(ctx.context_percent)}{model}")
    else:
        lines.append(f"{'CONTEXT':<8} --")
    today = snap.today
    cost = "--" if today.cost_usd is None else text.money(today.cost_usd)
    lines.append(f"{'TODAY':<8} {cost} estimated, {today.sessions} session(s)")
    s = snap.sessions
    lines.append(f"SESSIONS busy {s.busy}, waiting {s.waiting}, idle {s.idle}")
    for source, label in (("statusline", "status line"), ("mod", "mod")):
        at = snap.last_seen.get(source)
        lines.append(f"{label:<11} {'--' if at is None else text.age(snap.now - at).lower()}")
    return lines


def as_json(snap: Snapshot) -> dict:
    windows = {
        kind: {
            "percent": seen.window.percent,
            "resets_at": seen.window.resets_at,
            "read_at": seen.captured_at,
            "source": seen.source,
        }
        for kind, seen in snap.windows.items()
    }
    ctx = snap.context
    return {
        "configured": snap.configured,
        "inbox": snap.location,
        "now": snap.now,
        "windows": windows,
        "context": None if ctx is None else {"percent": ctx.context_percent, "model": ctx.model},
        "today": {"cost_usd": snap.today.cost_usd, "sessions": snap.today.sessions},
        "sessions": {"busy": snap.sessions.busy, "waiting": snap.sessions.waiting, "idle": snap.sessions.idle},
        "last_seen": snap.last_seen,
    }


def _stamp() -> str:
    return time.strftime("%Y%m%d-%H%M%S")


def _confirm(answer: Callable[[str], str], out: TextIO, assume_yes: bool, interactive: bool) -> bool:
    if assume_yes:
        return True
    if not interactive:
        print("Not changed: run it in a terminal to answer, or pass --yes.", file=out)
        return False
    try:
        return answer("Change these files? [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def _full(path: str) -> Path:
    """A folder given on the command line, absolute: it ends up in a status line command run in other folders."""
    return paths.absolute(path)


def _inbox_for_bridges(args: argparse.Namespace) -> Path:
    """The inbox given, else the one the bridges here write to (in WSL: the Windows plugin's)."""
    return _full(args.inbox) if getattr(args, "inbox", None) else paths.bridge_inbox()


def default_shell(platform: str | None = None, git_bash=paths.git_bash) -> str:
    """Where Claude Code runs status line commands: a POSIX shell (on Windows Git Bash, when installed), else
    PowerShell."""
    platform = sys.platform if platform is None else platform
    return installer.POWERSHELL if platform == "win32" and not git_bash() else installer.POSIX


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description=f"{NOTICE} Shows Claude plan usage from the status line bridge and the companion Claude Code mod,"
        " and installs the bridge.",
        epilog="exit codes: 0 done, 1 error, 2 usage, 3 not confirmed (nothing changed)",
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {VERSION}")
    parser.add_argument("--simulator", metavar="SCENARIO", help=f"read a simulated inbox: {', '.join(SCENARIOS)}")
    sub = parser.add_subparsers(dest="command", required=True)
    status = sub.add_parser("status", help="what the plugin would show now")
    status.add_argument("--inbox", help="read this inbox folder instead of this system's")
    status.add_argument("--json", action="store_true", help="machine-readable output")
    sub.add_parser("inbox", help="the folder the bridges on this system write to")
    bridge = sub.add_parser("bridge", help="the status line bridge")
    actions = bridge.add_subparsers(dest="action", required=True)
    for name, text_ in (("show", "whether it is installed"), ("install", "install it"), ("uninstall", "remove it")):
        p = actions.add_parser(name, help=text_)
        p.add_argument(
            "--config-dir", help="Claude Code's configuration folder (default: CLAUDE_CONFIG_DIR or ~/.claude)"
        )
        if name != "show":
            p.add_argument("--yes", action="store_true", help="do not ask")
        if name == "install":
            p.add_argument("--inbox", help="the folder to write to (default: this system's plugin inbox)")
            p.add_argument(
                "--shell",
                choices=installer.SHELLS,
                help="posix (sh; on Windows when Git Bash is installed) or powershell (Windows without Git Bash)",
            )
    sub.add_parser("mod", help="how to install the companion Claude Code mod")
    container = sub.add_parser("devcontainer", help="let Claude Code in dev containers reach the inbox")
    steps = container.add_subparsers(dest="action", required=True)
    for name, text_ in (
        ("show", "the link and the lines a project's devcontainer.json needs"),
        ("link", "make the link (run it where the containers start: WSL, macOS, Linux)"),
        ("unlink", "remove the link"),
    ):
        p = steps.add_parser(name, help=text_)
        p.add_argument(
            "--config-dir", help="Claude Code's configuration folder (default: CLAUDE_CONFIG_DIR or ~/.claude)"
        )
        if name != "show":
            p.add_argument("--yes", action="store_true", help="do not ask")
        if name == "link":
            p.add_argument("--inbox", help="the inbox to link to (default: the one the bridges and the mod here use)")
    return parser


def main(
    argv: Sequence[str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    answer: Callable[[str], str] = input,
    interactive: bool | None = None,
    platform: str | None = None,
) -> int:
    """Run the command line; returns the exit code (see the module docstring)."""
    out = out or sys.stdout
    err = err or sys.stderr
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as e:  # argparse already printed the message (or --help / --version)
        return EXIT_USAGE if e.code else 0
    interactive = sys.stdin.isatty() if interactive is None else interactive
    try:
        if args.command == "status":
            return _status(args, out)
        if args.command == "inbox":
            print(_inbox_for_bridges(args), file=out)
            return 0
        if args.command == "mod":
            return _mod(out)
        if args.command == "devcontainer":
            return _devcontainer(args, out, err, answer, interactive, sys.platform if platform is None else platform)
        return _bridge(args, out, answer, interactive)
    except SimulatorSetting as e:
        print(f"{PROG}: {e}", file=err)
        return EXIT_USAGE
    except (installer.BridgeError, OSError) as e:
        print(f"{PROG}: {e}", file=err)
        return EXIT_ERROR


def _status(args: argparse.Namespace, out: TextIO) -> int:
    clock = SystemClock()
    env = dict(os.environ)
    if args.simulator:
        env[SIMULATOR_VARIABLE] = args.simulator
    if args.simulator or scenario_from(env):
        inbox = default_inbox(clock, env)
    else:  # what the plugin reads; in WSL the Windows plugin's inbox. Reading only: nothing is cleaned up here
        inbox = FileInbox(_inbox_for_bridges(args), clean_up=False)
    snap = snapshot.read(inbox, clock)
    if args.json:
        print(json.dumps(as_json(snap), indent=2), file=out)
    else:
        print("\n".join(describe(snap)), file=out)
    return 0


def _mod(out: TextIO) -> int:
    inbox = paths.bridge_inbox()
    lines = [
        NOTICE,
        "The companion mod reports plan usage and each session's state from the terminal, the VS Code extension and",
        "the desktop app's Code tab. Install it with the Claude Code of this system (for WSL sessions, also those of",
        "the desktop app, inside WSL; a mod installed on Windows does not run there):",
        f"  claude plugin marketplace add {MARKETPLACE}",
        f"  claude plugin install {MOD_PLUGIN}",
        "When Claude Code asks for the inbox folder (or later in /config), give:",
        f"  {inbox}",
        "Leave it empty to use the folder from `claude-monitor bridge install`, or %LOCALAPPDATA% on Windows.",
        "Dev containers do not see this folder: `claude-monitor devcontainer show` says how they can.",
    ]
    print("\n".join(lines), file=out)
    return 0


def _inbox_for_link(args: argparse.Namespace, config: Path) -> Path:
    """The inbox given, else the one the mod here writes to: CLAUDE_MONITOR_INBOX, the inbox `bridge.json` records,
    else this system's (in WSL the Windows plugin's)."""
    given = args.inbox or os.environ.get(paths.INBOX_VARIABLE)
    if given:  # the path inside a container stays as it is, for plan_link to refuse (Windows would make it C:\mnt)
        return Path(given) if Path(given).as_posix() == devcontainer.CONTAINER_INBOX else _full(given)
    recorded = (installer.load_state(config) or {}).get("inbox")
    if isinstance(recorded, str) and os.path.isabs(recorded):
        return Path(recorded)
    return paths.bridge_inbox()


def _link_state(st: devcontainer.LinkStatus) -> str:
    if st.working:
        return f"points at the inbox {st.target}"
    if st.kind == "link":
        return (
            f"points at {st.target}, which does not exist: a container that mounts it does not start."
            " Run `claude-monitor devcontainer link` again, or `unlink`."
        )
    if st.kind == "missing":
        return "not made yet: run `claude-monitor devcontainer link` here (in WSL, not in a container)."
    if st.kind == "folder":
        return "a plain folder (made by a dev container before the link): `claude-monitor devcontainer link` swaps it."
    return "something else is there: move it away, then run `claude-monitor devcontainer link`."


WINDOWS_CONTAINERS = (
    "Dev containers start from WSL here (or on macOS, Linux): run `claude-monitor devcontainer` in WSL, where the"
    " link goes into WSL's ~/.claude. Containers started from a Windows folder are not covered."
)


def _devcontainer(
    args: argparse.Namespace,
    out: TextIO,
    err: TextIO,
    answer: Callable[[str], str],
    interactive: bool,
    platform: str,
) -> int:
    if platform == "win32":
        print(WINDOWS_CONTAINERS, file=out if args.action == "show" else err)
        return 0 if args.action == "show" else EXIT_ERROR
    config = _full(args.config_dir) if args.config_dir else paths.claude_config_dir()
    if args.action == "show":
        st = devcontainer.inspect_link(config)
        print(f"Link for dev containers: {st.path}", file=out)
        print(f"  {_link_state(st)}", file=out)
        print("Add to each project's .devcontainer/devcontainer.json (merge with its own), then rebuild:", file=out)
        for line in devcontainer.snippet(config, Path.home()):
            print(f"  {line}", file=out)
        print("Keep the mod's inbox option empty: it would win over CLAUDE_MONITOR_INBOX.", file=out)
        return 0
    plan: devcontainer.LinkPlan | devcontainer.UnlinkPlan
    if args.action == "link":
        plan = devcontainer.plan_link(config, _inbox_for_link(args, config))
    else:
        plan = devcontainer.plan_unlink(config)
    if not plan.changes_anything:
        for line in plan.describe():
            print(line, file=out)
        print("Nothing to change.", file=out)
        return 0
    print(NOTICE, file=out)
    for line in plan.describe():
        print(line, file=out)
    if not _confirm(answer, out, args.yes, interactive):
        print("Nothing was changed.", file=out)
        return EXIT_NOT_CONFIRMED
    plan.apply()
    print("Done. Rebuild the dev containers that mount it." if args.action == "link" else "Removed.", file=out)
    return 0


def _bridge(args: argparse.Namespace, out: TextIO, answer: Callable[[str], str], interactive: bool) -> int:
    config = _full(args.config_dir) if args.config_dir else paths.claude_config_dir()
    if args.action == "show":
        st = installer.inspect(config)
        print(f"Claude Code settings: {config / 'settings.json'}", file=out)
        print(f"Bridge installed: {'yes' if st.installed else 'no'}", file=out)
        if st.installed:
            print(f"Inbox: {st.inbox}", file=out)
            print(f"Passes the JSON on to: {st.chained or '(nothing)'}", file=out)
        elif st.command:
            print(f"Current status line: {st.command}", file=out)
        return 0
    if args.action == "install":
        shell = args.shell or default_shell()
        plan = installer.plan_install(config, _inbox_for_bridges(args).as_posix(), shell, _stamp())
    else:
        plan = installer.plan_uninstall(config, _stamp())
        if not plan.changes_anything:
            print("The bridge is not installed; nothing to remove.", file=out)
            for line in plan.describe():
                print(line, file=out)
            return 0
    print(NOTICE, file=out)
    for line in plan.describe():
        print(line, file=out)
    if not _confirm(answer, out, args.yes, interactive):
        print("Nothing was changed.", file=out)
        return EXIT_NOT_CONFIRMED
    plan.apply()
    if plan.backup is not None:  # the name actually written: -2, -3, ... when a backup of that second exists
        print(f"Backup written: {plan.backup}", file=out)
    print(
        "Done. Claude Code picks the status line up on its next update." if args.action == "install" else "Removed.",
        file=out,
    )
    return 0


def run() -> None:
    sys.exit(main())
