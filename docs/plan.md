# Integration plan: Claude Monitor plugin for MiraBox Stream Dock

Proposed on 2026-12-22 and confirmed by the user the same day, with the decisions recorded in
[feasibility.md](feasibility.md#decisions): only the status line bridge and the companion Claude Code mod are built.
Unofficial; not affiliated with or endorsed by Anthropic. The feasibility report is [feasibility.md](feasibility.md); the design candidates are in
[design.md](design.md).

## Goal

See Claude usage at a glance on the Stream Dock N4 Pro control bar and keys:

- the plan's 5-hour and weekly windows, with the time until each resets;
- tokens and an estimated cost;
- whether a Claude Code session is working or waiting for you.

It should work however Claude is used: Claude Code in a terminal (Windows, WSL, macOS), the VS Code extension,
the desktop app's Code tab, and the chat apps through the shared plan limits.

## Environment

- Service: Claude, Pro / Max / Ultra subscription (plan windows), optionally a Claude Console organization (API
  usage and cost). Claude Code 2.1.353 in WSL and current versions on Windows on the developer's PC.
- Stream Dock device: N4 Pro (keys 144x144, knob segment 176x112). Stream Dock version on this PC: to confirm in
  step 15 (the sibling plugins verified 3.10.206).
- Operating systems: Windows 11 (tested here), macOS 11 or later (built by CI, test procedure in
  [testing-macos.md](testing-macos.md)). Stream Dock has no Linux version.
- Plugin id: `com.unotakashi.claudemonitor`. Language: Python 3.12, websocket-client, Pillow, PyInstaller, as in
  the sibling plugins.

## Actions

| UUID suffix | Controller | Shows | Press | Turn | Settings |
|---|---|---|---|---|---|
| `usage` | Knob | One meter at a time: the meter's name, the time until its reset, the share used in large type, its state (used, near limit, limit, offline, no data, set up), a bar with a pace tick. A badge when a session waits for you | Read again now (also runs the `/usage` source once, if enabled) | Next / previous meter, stopping at the ends: 5-hour, weekly, per-model weekly (with `/usage`), context of the latest session, tokens today, estimated cost today | Sources, meters to step through, warning threshold (default 80 %), theme (`mono` default), environments (Windows, WSL distribution, both) |
| `usage-key` | Keypad | The same meter on a key face (layout chosen from the key-face sheet) | Next meter, wrapping around | - | Same as the knob |
| `sessions` | Keypad | Claude Code sessions across the chosen environments: an icon for idle, working or waiting for you, with the count as the title ("2", "1 waiting") | Acknowledge: stop highlighting the sessions that wait now, until a new one waits | - | Sources (hooks, `claude agents --json`, session registry), environments, count idle sessions or not |
| `sessions-knob` (optional, later) | Knob | Session list: name, state, model, context % | Acknowledge | Step through sessions | Same as `sessions` |

Every action shows the same data source states: `--` until a first reading, the last reading dimmed with its age
when the source goes quiet, "SET UP" when no source is configured.

## Sources and settings

One shared poller per source, running only while a control that needs it is visible. Each source is chosen in
the property inspector (a multi-select "Sources" with "Auto" as the default).

| Source | Default | Reads | Interval |
|---|---|---|---|
| Status line bridge (official) | on in Auto | Files the bridge writes: `<bridge dir>/statusline/<session_id>.json`. The plugin reads only `rate_limits`, `cost`, `context_window`, `model`, `session_id` and the write time | Check the file times every 2 s |
| Companion mod (official; a separate Claude Code plugin, if chosen) | on in Auto | `<bridge dir>/mod/<session>.json`: `rateLimits`, `cost`, `context`, activity | Every 2 s |
| Hooks bridge (official) | on in Auto | `<bridge dir>/hooks/<session_id>.json`: last event, notification type, time | Every 2 s |
| `/usage` through the user's `claude` (official, experimental) | off; opt-in, after consent | Runs `claude -p "/usage" --output-format stream-json --no-session-persistence` (Windows, `wsl.exe -d <distro> -- <claude>`, or macOS) and reads `usage_report` | Every 10 min while visible, plus on a press; never more often than every 60 s |
| `claude agents --json` (official) | on in Auto when `claude` is found | `status`, `waitingFor`, `kind` | Every 5 s while the sessions key is visible |
| Session registry (undocumented) | off; opt-in | `~/.claude/sessions/*.json`: `status`, `entrypoint`, `updatedAt` only | Every 3 s |
| Transcripts (undocumented) | off; opt-in | New lines of `~/.claude/projects/**/*.jsonl`: `message.usage`, `message.model`, `timestamp`, ids for de-duplication only | Tail changed files every 10 s |
| Admin API (official, API organizations) | off; opt-in | `GET /v1/organizations/usage_report/messages` (today, 1-hour buckets), `GET /v1/organizations/cost_report` (this month) | Every 5 min while visible |

`<bridge dir>` is the plugin's own folder for incoming data:

- Windows: `%LOCALAPPDATA%\ClaudeMonitorStreamDock\`. The WSL bridge writes there through `/mnt/c/...`, because
  WSL in NAT mode cannot reach Windows at `127.0.0.1`.
- macOS: `~/Library/Application Support/ClaudeMonitorStreamDock/`.

Merging:

- Plan windows are account-wide, so the newest reading from any source wins. A window is dropped once its reset
  time passes, as Claude Code does.
- Readings older than 15 minutes are shown dimmed with their age.
- Several environments are summed for sessions and tokens and kept apart for plan windows (feasibility open
  question: several accounts).

## Service calls

| Gesture or timer | Call | Read / write | Expected latency |
|---|---|---|---|
| Timer while a control is visible | Read the bridge files (stat, then read changed files) | read, local | < 10 ms; files on `\\wsl.localhost` slower (to measure) |
| Knob press, or the 10-minute timer (if enabled) | `claude -p "/usage" --output-format stream-json --no-session-persistence` | read (through Claude Code) | Seconds (Claude Code start-up); to measure in the probe |
| Timer for the sessions key | `claude agents --json` | read, local | < 2 s (to measure) |
| 5-minute timer (if enabled) | Admin API usage and cost report | read, HTTPS | < 2 s; data about 30 min late (usage), daily (cost) |

Polling budget: local reads are free. `/usage`: at most 6 runs an hour while visible (about 144 a day if left
on all day). Admin API: 288 calls a day at most, well under the documented "once per minute".

## Feedback

- While waiting for a first reading: `--`.
- On a failed read: the last value stays, dimmed after 15 minutes with "OFFLINE" and its age. `showAlert` only on
  a press whose refresh failed.
- Limit reached: "LIMIT" with the time until the reset; the status theme turns it red.
- A session waiting for permission or input: a badge on the usage controls; the sessions key shows its "waiting"
  picture until acknowledged or answered.

## Credentials

- None for the default sources: Claude Code writes the data on the user's machine.
- `/usage`: the user's existing Claude Code sign-in, used by Claude Code itself. The plugin never reads, stores
  or forwards tokens.
- Admin API: an Admin API key from `ANTHROPIC_ADMIN_KEY` in the environment, or from `credentials.env` next to
  the executable (or the file named by `PLUGIN_CREDENTIALS_FILE`). Never in settings, the manifest or logs. The
  README warns that this key manages the whole organization.
- Never: `.credentials.json`, the macOS Keychain, browser cookies, `api.anthropic.com/api/oauth/*`, claude.ai
  endpoints.

## Safety

- Allowed writes, at run time: only the plugin's own files (logs, its bridge folder's cleanup of files older than
  a day).
- Setup helper (only when the user asks, with a backup): add the bridge's `statusLine` and `hooks` entries to the
  user's Claude Code settings. An existing status line command is kept and chained. Or show the snippet for the
  user to paste.
- Never send a prompt to Claude, never start a session that spends tokens. `/usage` is the only command the
  plugin may run through Claude Code, and only after consent.
- Never print or log message content, prompts, file paths of projects, or tokens. Logs carry counts and states
  only.
- No network requests unless the Admin API source is enabled.

## Tests

- Tests never touch the real Claude account, the real `~/.claude` or the network.
- Fakes:
  - fixture folders with synthetic status line JSON, hook files, mod files, session registry files and
    transcripts (no real data);
  - a fake `claude` executable that prints recorded `agents --json` and `stream-json` output;
  - a local fake HTTP server for the Admin API;
  - the skill's fake Stream Dock (`fake-streamdock.mjs`) for end-to-end runs.
