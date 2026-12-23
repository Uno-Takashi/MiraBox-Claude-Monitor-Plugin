# Integration plan: Claude Monitor (Unofficial) for MiraBox Stream Dock

Proposed on 2026-12-22 and confirmed by the user the same day, with the decisions recorded in
[feasibility.md](feasibility.md#decisions): only the status line bridge and the companion Claude Code mod are built.
Unofficial; not affiliated with or endorsed by Anthropic. This page describes what version 0.1.0 does.

## Goal

See Claude usage at a glance on the Stream Dock N4 Pro control bar and keys:

- the plan's 5-hour and weekly windows, with the time until each resets;
- the context and estimated cost of Claude Code sessions;
- whether a Claude Code session is working or waiting for you.

It should work however Claude is used: Claude Code in a terminal (Windows, WSL, macOS), the VS Code extension, the
desktop app's Code tab, and the chat apps through the shared plan windows.

## Environment

- Service: Claude, Pro / Max / Ultra subscription (the plan windows exist only there). Claude Code 2.1.353 in WSL and
  current versions on Windows on the developer's PC.
- Stream Dock device: N4 Pro (keys 144x144, knob segment 176x112). Stream Dock version on this PC: to confirm in
  step 15 (the sibling plugins verified 3.10.206).
- Operating systems: Windows 11 (built and smoke-tested here), macOS 11 or later (built by CI, test procedure in
  [testing-macos.md](testing-macos.md)). Stream Dock has no Linux version; the command line runs on Linux and WSL.
- Plugin id: `com.unotakashi.claudemonitor`. Python 3.12, websocket-client, Pillow, PyInstaller, as in the sibling
  plugins; the mod in plain JavaScript.

## Actions

| UUID suffix | Controller | Shows | Press | Turn | Settings |
|---|---|---|---|---|---|
| `usage` | Knob | Layout A: the meter's name, a clock and the time until its reset, the share in large type, the state (USED, NEAR LIMIT, LIMIT, an age, NO DATA, SET UP), the other window, a bar with a pace tick; a badge and "N WAITING" when a session waits | Read the inbox again (also a tap on the screen above it) | Next / previous meter, stopping at the ends: 5-hour, weekly, context, today | `meter`, `threshold` (50-90, default 80), `theme` (`mono` default, `status`, `accent`) |
| `usagekey` | Keypad | Key face B: the same, stacked | Next meter, wrapping around | - | Same as the knob |
| `sessions` | Keypad | The terminal icon: idle (cursor), working (three squares), waiting (exclamation mark), and a caption ("2 BUSY", "1 WAITING", "1 IDLE", "NO DATA", "SET UP") | Acknowledge the sessions that wait now | - | `theme` |

A turn or press that changes the meter saves it in the action's settings. Every picture is resent when anything on
it changes and never when identical.

## Sources

| Source | Reads | When |
|---|---|---|
| Status line bridge (`bridge.sh`, `bridge.ps1`) | Claude Code's status line input, saved as `<inbox>/statusline/<environment>--<session>.json`: the plugin reads `rate_limits`, `cost.total_cost_usd`, `context_window.used_percentage`, `model`, `session_id` | Claude Code runs it after each assistant message; the plugin polls every 2 s |
| Companion mod (`streamdock-usage-bridge`) | `<inbox>/mod/<session>.json` (format 1): windows, cost, context, model, state, ended | Claude Code fires `session.measure` / `session.state`; the plugin polls every 2 s |

`<inbox>` is the plugin's own folder (`%LOCALAPPDATA%\ClaudeMonitorStreamDock\inbox`, macOS
`~/Library/Application Support/ClaudeMonitorStreamDock/inbox`); Claude Code in WSL writes into the Windows folder
through `/mnt/c`. Merging: the newest reading of each window wins (the windows are account-wide); a window is dropped
once its reset time has passed; a reading older than 15 minutes is shown dimmed with its age; today's cost is the
sum of each session's latest cost since local midnight; the sessions key counts the mod's newest state per session.

Not built (see feasibility.md): `/usage` runs, hooks, `claude agents --json`, transcripts, the session registry,
OpenTelemetry, the Admin API, OAuth tokens and cookies.

## Service calls

| Gesture or timer | What happens | Read / write | Latency |
|---|---|---|---|
| Every 2 s while an action is visible | List the inbox's two folders, parse the files that changed | read, local | milliseconds |
| Knob press or tap | The same, at once | read, local | milliseconds |
| `claude-monitor bridge install` / `uninstall` (the person, with consent) | Change Claude Code's `settings.json` (backup first) and write or delete the bridge files | write, local | - |

No network request anywhere. Polling budget: a folder listing every 2 seconds while visible.

## Feedback

- Before the first reading: the state image (`--`), then "SET UP" (no inbox) or "NO DATA".
- A failed read: the last snapshot stays; logged once per distinct message.
- Old readings: dimmed with their age; the time to the reset stays right.
- Limit reached: "LIMIT" and the time until the reset (red in `status`).
- A session waiting: the sessions key's exclamation mark and "N WAITING", a badge on the usage controls, until a
  sessions key is pressed or the wait ends.

## Credentials

None. The bridge and the mod run inside the user's own Claude Code; the plugin reads files. Nothing reads Claude
sign-ins (`.credentials.json`, the Keychain), API keys or cookies.

## Safety

- Writes at run time: only the plugin's inbox clean-up (its own `*.json` / `*.tmp` older than a day) and its log.
- Claude Code's settings change only through `claude-monitor bridge install` / `uninstall`, after showing the change
  and asking, with a backup; an existing status line is kept and chained; a broken `settings.json` is never touched.
- The mod only writes its own records; it never reads prompts, messages or files, and passes every event on unchanged.
- Never: network requests, sending prompts, starting Claude Code, installing anything into Claude Code by itself.

## Tests

- Real Claude Code, the real `~/.claude`, the network and Stream Dock are never used by tests.
- Fakes: `FakeInbox`, `FakeClock`, a manual scheduler, held jobs, temporary inbox and configuration folders, the
  simulator's scenarios, a fake Stream Dock (`websockets`, and the skill's `fake-streamdock.mjs`), a fake `$` for the
  mod, and the contract test between the mod and the parser.
