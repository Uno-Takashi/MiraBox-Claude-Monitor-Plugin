# Service reference

Everything Claude Monitor (Unofficial) reads and writes, where each format comes from, and what was verified. The
plugin makes **no network request**: it reads files that two official Claude Code extension points write into its
inbox folder. Every field the code reads is listed here; add new ones in the same change (and in
`src/claude_monitor/domain/formats.py`, the companion mod and `tests/test_companion_contract.py`).

Not affiliated with or endorsed by Anthropic.

## Sources

| Source | What it covers | Terms | Checked |
|---|---|---|---|
| [Claude Code: status line](https://code.claude.com/docs/en/statusline) | the status line input JSON (`session_id`, `model`, `cost`, `context_window`, `rate_limits`), when the status line runs, Windows shells | Claude Code's terms (consumer or commercial) | 2026-12-22 |
| [Claude Code: mods overview](https://code.claude.com/docs/en/plugins/mods/overview), [mods API](https://code.claude.com/docs/en/plugins/mods/api), [type declarations](https://github.com/anthropics/claude-code/blob/main/mods/types/claude-code.d.ts) | `session.start`, `session.measure` (`rateLimits` with `kind`, `percentUsed`, `resetsAt`; `cost.usd`; `context.percent`), `session.state` (`status`, `waitingFor`), `session.end`, `$.session.id/model/surface`, `$.env.get`, `$.fs.read/write`, `$.clock.now`; where mods run | same | 2026-12-22 |
| [Claude Code: plugin manifest](https://code.claude.com/docs/en/plugins/manifest-reference) and [marketplaces](https://code.claude.com/docs/en/plugin-marketplaces) | the mod's `plugin.json` with a `userConfig` option, the repository's `marketplace.json` | same | 2026-12-22 |
| [Claude Code: settings](https://code.claude.com/docs/en/settings-reference#statusline) | `statusLine` (`type`, `command`, `padding`, `refreshInterval`), `CLAUDE_CONFIG_DIR` | same | 2026-12-22 |
| [Claude Code: legal and compliance](https://code.claude.com/docs/en/legal-and-compliance) | no collecting or intermediating of Claude.ai credentials or session tokens: why nothing here reads them | - | 2026-12-22 |
| [Microsoft: WSL networking](https://learn.microsoft.com/en-us/windows/wsl/networking) | in NAT mode, Linux reaches a Windows server only at the host IP: why the bridges write files | - | 2026-12-22 |

## The inbox

The plugin's own folder for incoming readings:

| System | Inbox |
|---|---|
| Windows | `%LOCALAPPDATA%\ClaudeMonitorStreamDock\inbox` |
| macOS | `~/Library/Application Support/ClaudeMonitorStreamDock/inbox` |
| Linux (command line only) | `$XDG_STATE_HOME/claude-monitor-streamdock/inbox` (`~/.local/state/...`) |
| WSL (bridges) | the Windows inbox through `/mnt/c/Users/<you>/AppData/Local/ClaudeMonitorStreamDock/inbox`, found with `cmd.exe /d /c echo %LOCALAPPDATA%` and `wslpath -u` |
| anywhere | `CLAUDE_MONITOR_INBOX` overrides the folder |

Layout and handling (`adapters/inbox/files.py`):

- `statusline/<environment>--<session id>.json`: written by the status line bridge, overwritten on every status
  line update. `<environment>`: `wsl-<distribution>`, `windows`, `linux`, `darwin`, or the lower-cased `uname -s`
  (Git Bash: `mingw64_nt-...`).
- `mod/<session id>.json`: written by the companion mod.
- The plugin reads both folders every 2 seconds while one of its actions is on screen, only `*.json` files up to
  256 KiB, parses a file again only when its size or modification time changed, keeps the last reading of a file it
  cannot decode (a write under way), and deletes `*.json` and leftover `*.tmp` files older than 24 hours. Nothing
  else in the inbox is touched. No inbox folder means "not set up".

## Formats read

### Status line file

Claude Code's status line input, saved unchanged by the bridge. The file may hold other documented fields (the
working folder, the session name, the repository, ...): the plugin never reads them.

| Field | Type | Used for | Notes |
|---|---|---|---|
| `session_id` | string `[A-Za-z0-9_.-]{1,100}` | the session (else the file name's) | |
| `model.display_name`, else `model.id` | string | the context meter's detail | printable characters, 80 at most |
| `cost.total_cost_usd` | number | today's estimated cost | "Estimated session cost in USD, computed client-side at list price" |
| `context_window.used_percentage` | number or null | the context meter | clamped to 0-100 |
| `rate_limits.<kind>.used_percentage` | number | the window meters | `kind` `[a-z0-9_]{1,40}`: `five_hour`, `seven_day` (`spend_limit` behind a gateway is read but not shown) |
| `rate_limits.<kind>.resets_at` | number, Unix seconds | time until the reset, the pace tick | |

Captured at: the file's modification time.

### Mod record (format 1)

Written by `companion/hooks/register.js`:

```json
{"format": 1, "source": "mod", "session_id": "...", "environment": "wsl-Ubuntu", "surface": "vscode",
 "captured_at": 1800000005000, "model": "Opus",
 "rate_limits": [{"kind": "five_hour", "percent": 23.5, "resets_at": 1800007200}],
 "cost_usd": 1.25, "context_percent": 12,
 "state": {"status": "waiting", "waiting_for": "permission prompt", "since": 1800000000000},
 "ended": false}
```

| Field | From (mods API) | Notes |
|---|---|---|
| `session_id` | `$.session.id()` | records with an id outside `[A-Za-z0-9_.-]{1,100}` are not written |
| `environment` | `WSL_DISTRO_NAME`, `OS`, `HOME` through `$.env.get` | `wsl-<distribution>`, `windows`, `darwin`, `linux` |
| `surface` | `$.session.surface()` | not shown; for diagnosis |
| `captured_at` | `$.clock.now()` | Unix milliseconds |
| `model` | `$.session.model()` | |
| `rate_limits[]` | `session.measure`: `rateLimits[].kind`, `.percentUsed`, `.resetsAt` (ISO 8601, converted to Unix seconds) | |
| `cost_usd` | `session.measure`: `cost.usd` | "an estimate, not the bill" |
| `context_percent` | `session.measure`: `context.percent` | |
| `state` | `session.state`: `status` (`busy`, `waiting`, `idle`), `waitingFor`; `since` = when the status changed | |
| `ended` | `session.end` | an ended session no longer counts |

The mod hooks only `session.start`, `session.measure`, `session.state` and `session.end`, passes every event on
unchanged, writes one record at a time, and never reads prompts, messages, tool calls or project files. Its inbox:
the `inbox` option (`userConfig`), else `CLAUDE_MONITOR_INBOX`, else `inbox` in
`<CLAUDE_CONFIG_DIR or ~/.claude>/claude-monitor/bridge.json`, else `%LOCALAPPDATA%\ClaudeMonitorStreamDock\inbox`;
without one it writes nothing.

## What the bridge writes

`bridge.sh` / `bridge.ps1` (`adapters/bridge/scripts.py`), run by Claude Code as the status line command:

1. read standard input completely (raw bytes);
2. take the session id with a pattern match (`"session_id": "<[A-Za-z0-9_.-]{1,100}>"`, else `unknown`);
3. write `<inbox>/statusline/.<name>.<pid>.tmp`, then move it over `<name>.json` (PowerShell: `File.Replace`);
4. print nothing, or with `--pass` / `-Pass` the same bytes, for the previous status line command after a pipe;
5. exit 0, whatever failed (a status line must not break Claude Code's screen).

## What the installer changes

Only when the person runs `claude-monitor bridge install` or `uninstall` and confirms (or passes `--yes`):

| File | Install | Uninstall |
|---|---|---|
| `<config>/settings.json` | backed up as `settings.json.claude-monitor-<time>.bak`, then `statusLine` = `{"type": "command", "command": <bridge> [| <previous command>], <previous padding / refreshInterval / ...>}`; every other key unchanged | backed up, then `statusLine` = the previous one, or removed if there was none; left alone if it is no longer the bridge |
| `<config>/claude-monitor/bridge.sh`, `bridge.ps1` | written | deleted |
| `<config>/claude-monitor/bridge.json` | `{"format": 1, "version", "inbox", "shell", "previous_status_line"}` | deleted (the folder too, if empty) |

`<config>` is `--config-dir`, else `CLAUDE_CONFIG_DIR`, else `~/.claude`. A `settings.json` that is not a JSON object
is never touched. The commands:

- POSIX: `sh '<config>/claude-monitor/bridge.sh' statusline '<inbox>' [--pass | <previous command>]`
- Windows (default there): `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<config>/claude-monitor/bridge.ps1" statusline "<inbox>" [-Pass | <previous command>]`.
  It works whether Claude Code runs the status line through Git Bash or PowerShell. Paths with `"`, `` ` ``, `$` or line
  breaks are refused.

## Errors and limits

| Condition | What the plugin shows |
|---|---|
| no inbox folder | "SET UP" |
| inbox, no reading of a window (free plan, no answer yet in the session, the window reset) | `--`, "NO DATA" |
| newest reading older than 15 minutes | the last value dimmed, its age ("25 MIN AGO"); the time to the reset stays right |
| share at or above the threshold (default 80 %) | "NEAR LIMIT" (amber in `status`) |
| share at 100 % | "LIMIT" with the time until the reset (red in `status`) |
| a file being written, or not JSON | the file's last reading |
| the inbox cannot be read | the last snapshot; logged once |

Timing: the status line runs after each assistant message (debounced 300 ms by Claude Code); `session.measure` fires
after each turn and when a window moves a whole point. The plugin polls every 2 seconds.

## Safety rules

- No network request anywhere (`tests/test_architecture.py` forbids network clients); the only socket is Stream
  Dock's local WebSocket.
- Never read Claude Code's credentials (`.credentials.json`, the Keychain), cookies, API keys or `.env` files.
- Read only the fields above. Logs carry counts and states, never content.
- Change Claude Code's settings only through the installer, after showing the change and asking, with a backup.

## Verified and untested

- Verified: the parsers against the documented formats and the mod's own output (contract test); the POSIX bridge
  on Linux (tests); the PowerShell bridge with Windows PowerShell on Windows 11 (raw bytes, non-ASCII text, replace in
  place, `-Pass`); the installer and the command line on temporary folders, also in the frozen Windows and Linux
  binaries (`scripts/cli_smoke.py`); the plugin in the frozen Windows binary against a fake Stream Dock
  (`scripts/exe_smoke.py`).
- Not yet verified with the real Claude Code: the status line bridge in a live session, the mod in the terminal,
  the VS Code extension and the desktop app, and on macOS. Whether the desktop app's Code tab runs status line
  commands is not documented.
