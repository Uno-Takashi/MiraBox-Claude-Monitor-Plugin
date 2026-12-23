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
| Linux (command line only) | `$XDG_STATE_HOME/claude-monitor-streamdock/inbox` (`~/.local/state/...`; a relative `XDG_STATE_HOME` is ignored, as the XDG specification says) |
| WSL (bridges) | the Windows inbox through `/mnt/c/Users/<you>/AppData/Local/ClaudeMonitorStreamDock/inbox`, found with `cmd.exe /d /c echo %LOCALAPPDATA%` and `wslpath -u` |
| dev container (the mod) | `/mnt/claude-monitor-inbox`, set as `CLAUDE_MONITOR_INBOX` in the container: a bind mount of `<config>/claude-monitor/inbox`, the link `claude-monitor devcontainer link` makes, where the containers start, to the inbox of that system (below) |
| anywhere | `CLAUDE_MONITOR_INBOX` overrides the folder; every inbox is made absolute |

Layout and handling (`adapters/inbox/files.py`):

- `statusline/<environment>--<session id>.json`: written by the status line bridge, overwritten on every status
  line update. `<environment>`: `wsl-<distribution>`, `windows` (Git Bash, MSYS, Cygwin and the PowerShell bridge),
  `linux`, `darwin`, or the lower-cased `uname -s` of another system.
- `mod/<session id>.json`: written by the companion mod.
- The plugin reads both folders every 2 seconds while one of its actions is on screen, only `*.json` files up to
  256 KiB, parses a file again only when its size or modification time changed (taking both from the open file, so a
  write between the listing and the read is timed right), keeps the last reading of a file it
  cannot decode (a write under way), and deletes `*.json` and leftover `*.tmp` files older than 24 hours. Nothing
  else in the inbox is touched. No inbox folder means "not set up". `claude-monitor status` reads the same way but
  deletes nothing; it reads the inbox the bridges on its system write to (in WSL the Windows plugin's).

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

Times: the file's modification time is when it was written. Claude Code writes the status line again with the
same figures (its `refreshInterval`, a permission-mode or vim toggle, `/compact`), so the plugin keeps, as the
reading's measure time, the modification time at which its figures (windows, cost, context, model) last changed.

### Mod record (format 1)

Written by `companion/hooks/register.js`:

```json
{"format": 1, "source": "mod", "session_id": "...", "environment": "wsl-Ubuntu", "surface": "vscode",
 "captured_at": 1800000006000, "measured_at": 1800000005000, "model": "Opus",
 "rate_limits": [{"kind": "five_hour", "percent": 23.5, "resets_at": 1800007200}],
 "cost_usd": 1.25, "context_percent": 12,
 "state": {"status": "waiting", "waiting_for": "permission prompt", "since": 1800000000000},
 "ended": false}
```

| Field | From (mods API) | Notes |
|---|---|---|
| `session_id` | `$.session.id()` | records with an id outside `[A-Za-z0-9_.-]{1,100}` are not written |
| `environment` | `WSL_DISTRO_NAME`, `OS`, `HOME` through `$.env.get` | `wsl-<distribution>`, `windows`, `darwin`, `linux` |
| `surface` | the first of `$.session.surfaces()` (else `$.session.surface()`) | not shown; for diagnosis |
| `captured_at` | `$.clock.now()` when written | Unix milliseconds |
| `measured_at` | `$.clock.now()` at the last `session.measure` | Unix milliseconds; null before the first; the figures' time |
| `model` | `$.session.model()` | |
| `rate_limits[]` | `session.measure`: `rateLimits[].kind`, `.percentUsed`, `.resetsAt` (ISO 8601, converted to Unix seconds) | |
| `cost_usd` | `session.measure`: `cost.usd` | "an estimate, not the bill" |
| `context_percent` | `session.measure`: `context.percent` | |
| `state` | `session.state`: `status` (`busy`, `waiting`, `idle`), `waitingFor`; `since` = when the status changed | |
| `ended` | `session.end`, for the session the event names (`e.sessionId`) | an ended session no longer counts |

Clocks: the record's times come from the clock of the machine Claude Code runs on, which can drift from the
plugin's (WSL and Windows). The plugin takes the file's modification time as the write time and moves `measured_at`
and `state.since` by the difference between it and `captured_at`. A wait is acknowledged by its identity (the
session and the mod's own `since`), never by comparing times.

The mod hooks only `session.start`, `session.measure`, `session.state` and `session.end`, passes every event on
unchanged (also when its own work fails), writes one record at a time, and never reads prompts, messages, tool calls
or project files. A `/clear` or a resume goes on under a new session id without a new `session.start`: the mod sees
the new id at the next event and starts a fresh record for it (the old one stays `ended`). Its inbox:
the `inbox` option (`userConfig`), else `CLAUDE_MONITOR_INBOX` (a dev container sets it to its mount of the inbox),
else `inbox` in `<CLAUDE_CONFIG_DIR or ~/.claude>/claude-monitor/bridge.json`, else
`%LOCALAPPDATA%\ClaudeMonitorStreamDock\inbox`; without one it writes nothing. Only an absolute path is used: `/...` on Linux, macOS and in WSL (a pasted Windows path
is no path there), `X:\...` or `X:/...` on Windows; a network or device path (`\\server\share`, `//server`,
`\\?\`, `\\.\`) is not used either, as Claude Code's file calls refuse network locations. Claude Code resolves a relative path under the
session's working folder, so `~/...` or `%LOCALAPPDATA%\...` would create folders inside the project; such a value is
skipped (the next place is tried) and reported once as a line in the transcript, which is not sent to the model.

## What the bridge writes

`bridge.sh` / `bridge.ps1` (`adapters/bridge/scripts.py`), run by Claude Code as the status line command:

1. read standard input completely (raw bytes); empty input writes nothing;
2. take the session id from the first `"session_id": "<[A-Za-z0-9_.-]{1,100}>"` (else `unknown`); `bridge.sh` makes
   its files readable by the user only (`umask 077`);
3. write `<inbox>/statusline/.<name>.<pid>.tmp`, then move it over `<name>.json` (PowerShell: `File.Replace`);
4. print nothing, or with `--pass` / `-Pass` the same bytes, for the previous status line command after a pipe;
5. exit 0, whatever failed (a status line must not break Claude Code's screen).

## What the installer changes

Only when the person runs `claude-monitor bridge install` or `uninstall` and confirms (or passes `--yes`):

| File | Install | Uninstall |
|---|---|---|
| `<config>/settings.json` | backed up as `settings.json.claude-monitor-<time>.bak`, then `statusLine` = `{"type": "command", "command": <bridge> [| <previous command>], <padding / refreshInterval / ... as they were>}`; every other key unchanged | backed up, then `statusLine` = the previous one, or removed if there was none; left alone if it is no longer the bridge |
| `<config>/claude-monitor/bridge.sh`, `bridge.ps1` | written | deleted |
| `<config>/claude-monitor/bridge.json` | `{"format": 1, "version", "inbox", "shell", "previous_status_line"}` | deleted (the folder too, if empty) |

`<config>` is `--config-dir`, else `CLAUDE_CONFIG_DIR`, else `~/.claude`; relative folders are made absolute. Safety:

- A `settings.json` that is not a JSON object is never touched (a byte order mark is fine), and one that changed
  between the plan and the answer is not overwritten (run the command again).
- A `settings.json` that is a symbolic link stays one: the file it points at is replaced, with its permissions.
- The command passed on is read back from the current status line command, so an edit made since installing is
  kept, and a missing `bridge.json` loses nothing (a note says so).
- A status line is the bridge when its command names this configuration folder's bridge script by its full path
  anywhere (a hand edit such as `bash` for `sh` is still recognised). A command that mentions a `claude-monitor`
  bridge script in another form keeps the scripts on uninstall (with a note), so it never points at a missing file.
- A backup is never overwritten (`...-2.bak` for a second change in the same second); the command line prints the
  name it actually wrote.

The commands:

- POSIX shell (Linux, macOS, WSL, and Windows when Git Bash is installed, where Claude Code uses Git Bash):
  `sh '<config>/claude-monitor/bridge.sh' statusline '<inbox>'`, chained as `... --pass | { <previous command>` and a
  line break and `}`: the group gives every statement of the previous command the input (a plain pipe would give it
  to the first only), and the line break keeps a trailing `# comment` from hiding the brace.
- Windows without Git Bash (Claude Code then uses PowerShell):
  `powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "<config>/claude-monitor/bridge.ps1" statusline "<inbox>"`,
  chained as `... -Pass | <previous command>`. A previous command with `;`, `&&`, `||`, `|` or a line break is
  refused (PowerShell would pass the input to its first part only): put it into a script file first. Paths with `"`,
  `` ` ``, `$` or line breaks are refused. `--shell posix|powershell` overrides the choice.

## The link for dev containers

A dev container does not see the inbox: in WSL it is the Windows folder under `/mnt/c`, and its path names the
Windows user, so a project's `devcontainer.json` cannot mount it by name. When the container mounts the host's
`~/.claude`, the mod installed there runs in the container (Claude Code finds the plugin's cache under the
container's home, although `installed_plugins.json` records the host's path), reads the host's `bridge.json`, and
cannot write to the `/mnt/c` inbox it names.

`claude-monitor devcontainer link` (run where the containers start: WSL, macOS or Linux) makes
`<config>/claude-monitor/inbox` a symbolic link to the inbox: `--inbox`, else `CLAUDE_MONITOR_INBOX`, else the inbox
in `bridge.json`, else this system's (in WSL the Windows plugin's). It shows the change and asks first, creates the
inbox folder when it is missing (a link to nothing would stop the containers from starting), replaces an old link,
and replaces a plain folder at that place only when it is empty or holds nothing but inbox files (`mod/*.json`,
`statusline/*.json`, `*.tmp`) that a container wrote before the link existed. It refuses
`/mnt/claude-monitor-inbox` (run inside a container) and a target inside the link. On Windows the command only says
to run it in WSL: containers started from a Windows folder are not covered. `unlink` deletes only the link
(and the `claude-monitor` folder if that leaves it empty); `show` prints its state and the lines a project needs:

```jsonc
"initializeCommand": "mkdir -p \"${localEnv:HOME}/.claude/claude-monitor/inbox\"",
"mounts": ["source=${localEnv:HOME}/.claude/claude-monitor/inbox,target=/mnt/claude-monitor-inbox,type=bind"],
"containerEnv": {"CLAUDE_MONITOR_INBOX": "/mnt/claude-monitor-inbox"}
```

- Docker mounts the folder a link points at (checked with Docker Desktop on WSL, a link to a folder on the Windows
  drive; the container's user could write there).
- A missing bind source is created as an empty folder owned by root (Docker Desktop) or refused (Docker Engine), and
  a link to a missing folder stops the container from starting. The `initializeCommand` makes the folder for people
  without the link, so the container starts; with a link to a deleted inbox the `mkdir` fails (`File exists`):
  `link` again or `unlink`.
- The mount gives the container the inbox folder only: it can read the readings of every environment (status line
  files hold working folders and session names) and could write readings of its own. A mounted `~/.claude` already
  gives it far more (Claude Code's sign-in, transcripts).
- The mod's `inbox` option, stored in the shared `settings.json`, wins over `CLAUDE_MONITOR_INBOX`: keep it empty.
- The status line command installed on the host names the host's paths, which the container does not have: only
  the mod reports from a container.

## Errors and limits

| Condition | What the plugin shows |
|---|---|
| no inbox folder | "SET UP" |
| several readings of one window | the window with the latest reset time (within 2 minutes counts as one), its highest share (usage only grows within a window), and the newest measurement of that share; old figures written again never win |
| inbox, no reading of a window (free plan, no answer yet in the session, the window reset) | `--`, "NO DATA" |
| newest reading older than 15 minutes | the last value dimmed, its age ("25 MIN AGO"); the time to the reset stays right |
| share at or above the threshold (default 80 %) | "NEAR LIMIT" (amber in `status`) |
| share at 100 % | "LIMIT" with the time until the reset (red in `status`) |
| a file being written, or not JSON | the file's last reading |
| the inbox cannot be read | the last snapshot; logged once |
| a busy or waiting session the mod has not written for 3 hours (a crash, `wsl --shutdown`) | counted as idle |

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
- Verified with Claude Code 2.1.355 against a local stand-in for the API (docs/feasibility.md, 2026-12-24): the mod
  loads on Windows and in WSL, also with the environment of the desktop app's WSL sessions, and its record reaches
  the Windows inbox; the installed status line commands write the inbox. The desktop app's WSL sessions run no status
  line command, so there only a mod installed inside WSL reports.
- Verified in live sessions (2026-12-24): the mod in the desktop app's WSL sessions and in a Windows session wrote
  the plan windows, cost, context and state, and the plugin combined them.
- Verified offline for dev containers (2026-12-24, docs/feasibility.md): with a configuration folder installed under
  one home folder and mounted at another, Claude Code 2.1.355 (and 2.1.353 in a VS Code dev container image) loads
  the mod; with the link mounted and `CLAUDE_MONITOR_INBOX` set, its record reached a folder on the Windows drive
  through Docker Desktop.
- Not yet verified with the real Claude Code: the status line bridge in a live terminal session, the mod in the VS
  Code extension (also in a rebuilt dev container) and on macOS. Whether the desktop app's Code tab runs
  status line commands in local sessions is not documented.
