"""Run the end-to-end scenarios (tests/e2e/test_e2e.py) against the packaged exe instead of main.py.

    uv run python scripts/exe_smoke.py [path/to/ClaudeMonitor.exe]   (ClaudeMonitor on macOS and Linux)

1. The simulator (CLAUDE_MONITOR_SIMULATOR=waiting): places the usage knob, the usage key and the sessions key,
   turns the knob, presses it and the keys, and asks for the property inspector's status.
2. A temporary inbox folder (CLAUDE_MONITOR_INBOX) with a status line file in it: the plugin reads the file and the
   knob shows it. This shows that the frozen exe reads real inbox files, not only the simulator.

Needs no Claude Code, no Claude account and no network, and never touches the real inbox or Claude Code's settings.
Fails if PyInstaller left out a module the plugin loads at run time.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tests.e2e.test_e2e as e2e  # noqa: E402


def main() -> int:
    name = "ClaudeMonitor.exe" if sys.platform == "win32" else "ClaudeMonitor"
    exe = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / name).resolve()
    if not exe.exists():
        print(f"{exe} not found: build it first (uv run pyinstaller --noconfirm main.spec)", file=sys.stderr)
        return 2

    def command(port: int) -> list[str]:
        return [str(exe), *e2e.plugin_command(port)[2:]]

    e2e.scenario(command, cwd=exe.parent)
    print("exe end-to-end (simulator): OK")
    e2e.inbox_check(command, cwd=exe.parent)
    print("exe reads an inbox folder (temporary status line file): OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
