# Contributing

Thanks for helping! Issues and pull requests are welcome. Claude Monitor is unofficial and not affiliated with or
endorsed by Anthropic; problems with Claude Code itself belong to Anthropic.

## Reporting a problem or a system

Open an issue with:

- the operating system, the MiraBox Stream Dock device and software version,
- the Claude Code version (`claude --version`), where it runs (the terminal, the VS Code extension or the desktop
  app's Code tab; Windows, WSL or macOS), and whether the plugin reads the status line bridge, the companion mod or
  both,
- what you expected and what you saw,
- the end of `%APPDATA%\HotSpot\StreamDock\plugins\com.unotakashi.claudemonitor.sdPlugin\logs\plugin.log`, or what
  `claude-monitor status` and `claude-monitor bridge show` print.

Never paste prompts, messages, tokens or keys: the plugin does not need them. A report that an untested setup works
(macOS, the desktop app's Code tab, another WSL distribution) is just as useful as a bug report.

## Pull requests

1. `uv sync`, then make your change with tests (no Claude Code or Claude account needed: use the simulated inboxes
   in `src/claude_monitor/adapters/simulator/` (`CLAUDE_MONITOR_SIMULATOR=normal`), temporary folders, or the
   in-memory fakes in `tests/application/fakes.py`). Keep the dependency rule of the layers
   (`tests/test_architecture.py`).
2. `uv run pytest -q`, `uv run ruff check .` and `uv run ruff format --check .` must pass; if you changed the
   companion mod, `node --test "companion/test/*.test.mjs"` too.
3. If you changed the pictures, run `scripts/make_images.py` and `scripts/screenshots.py` and commit the PNGs.
4. Add a line to `CHANGELOG.md` under *Unreleased* for user-visible changes.
5. Write code, comments and docs in English, and keep user-facing text saying that the plugin is unofficial.

Tests never touch the real Claude Code configuration (`~/.claude`), the real inbox, a Claude account or the
network. The plugin reads only what Claude Code itself hands to a status line command or a mod. Changes that would
read Claude's sign-in or credentials, call claude.ai or Anthropic endpoints with them, or start sessions that spend
tokens are not accepted (see Anthropic's [legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)
page).
