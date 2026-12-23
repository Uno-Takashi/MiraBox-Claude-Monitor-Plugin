# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Dev containers: `claude-monitor devcontainer link` makes `~/.claude/claude-monitor/inbox` a link to the plugin's
  inbox (in WSL the Windows one), and `claude-monitor devcontainer show` prints the lines a project's
  `devcontainer.json` needs to mount it at `/mnt/claude-monitor-inbox` and set `CLAUDE_MONITOR_INBOX`, so the companion
  mod reports from Claude Code sessions in the container (`unlink` removes the link). The status line does not report
  from a container's terminal. This repository's own dev container mounts the inbox.

### Changed

- WSL: the documentation and `claude-monitor mod` now say that the desktop app's WSL sessions run the mod when it is
  installed inside WSL (with WSL's own Claude Code), and that they run no status line command. Checked with Claude
  Code 2.1.355 against a local stand-in for the API.

## [0.1.0] - 2026-12-22

First version. Unofficial: not affiliated with or endorsed by Anthropic or MiraBox.

### Added

- Usage knob (N4 Pro control bar, layout "number and bar"): the plan's 5-hour window by default, with the share
  used, the time until it resets, the weekly share beside it and a bar with a pace tick. Turn for the weekly window,
  the context of the session used last and today's estimated cost (stops at the first and the last); press, or tap
  the screen above the knob, to read again.
- Usage key: the same meters on a key face; press for the next one (wraps around).
- Sessions key: the Claude Code sessions the companion mod reports, working, idle or waiting for you (a permission
  prompt, a question), with a count; press to acknowledge. A waiting session also shows as a badge on the usage
  controls until acknowledged.
- States: near the limit (from a threshold of 50 to 90 %, default 80 %), limit reached with the time until the
  reset, old readings (dimmed, with their age, after 15 minutes), no data yet, not set up.
- Themes per action: `mono` (white, the default), `status` (amber near the limit, red at it, blue for a waiting
  session) and `accent` (sky blue bars).
- The status line bridge (`bridge.sh` for POSIX shells, `bridge.ps1` for Windows PowerShell): saves Claude Code's
  status line input into the plugin's inbox and passes it on to the status line command you had.
- The companion Claude Code mod `streamdock-usage-bridge` (`companion/`, installed from this repository's
  marketplace): writes the plan windows, each session's cost, context and state from the terminal, the VS Code
  extension and the desktop app's Code tab. Local files only.
- `claude-monitor`, a command line for Windows, macOS and Linux (WSL): `status` (text or JSON), `inbox`, `mod`, and
  `bridge show|install|uninstall`, which shows the change, asks, backs up `settings.json` and restores your status
  line on removal; `--simulator` scenarios to try it without Claude Code.
- Claude Code in WSL writes into the Windows plugin's inbox through `/mnt/c` (no networking change needed).
- No network requests and no credentials: nothing reads Claude sign-ins, API keys or cookies.

[Unreleased]: https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/releases/tag/v0.1.0
