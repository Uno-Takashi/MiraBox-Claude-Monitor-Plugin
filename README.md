# Claude Monitor (Unofficial) for MiraBox Stream Dock

[![CI](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/actions/workflows/ci.yml)
[![Coverage](https://raw.githubusercontent.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/python-coverage-comment-action-data/badge.svg)](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/tree/python-coverage-comment-action-data)
[![Release](https://img.shields.io/github/v/release/Uno-Takashi/MiraBox-Claude-Monitor-Plugin)](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/total)](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/releases)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20(CLI)-informational)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A [MiraBox Stream Dock](https://www.mirabox.com/) plugin that shows your **Claude plan usage** on a knob or a key:
the **5-hour and weekly windows** with the time until each resets, the context and estimated cost of your Claude Code
sessions, and **whether a Claude Code session is waiting for you**. The figures come from Claude Code itself, through
two official extension points: its **status line** and a small **companion Claude Code mod**.

**Unofficial**: this project is not affiliated with, endorsed by or supported by Anthropic or MiraBox. "Claude" and
"Claude Code" are Anthropic's names; this plugin only reads what Claude Code hands to a status line command and to a
mod, and uses no Anthropic logo.

![Control-bar states](docs/images/knob-states.png)

*The control bar in every state: white by default, the status and accent themes below.*

## Features

- **Usage knob** (N4 Pro control bar): one meter at a time. The 5-hour window by default: the share used in large
  type, the time until it resets, the weekly share beside it, and a bar with a tick for how much of the window's time
  has gone (a bar ahead of the tick means you are using the window faster than it lasts). Turn for the weekly window,
  the context of the session used last, and today's estimated cost; press to read again.
- **Usage key**: the same meters on a key face; press for the next one.
- **Sessions key**: your Claude Code sessions, working, idle or **waiting for you** (a permission prompt, a question).
  Press to acknowledge; the highlight, also shown as a badge on the usage controls, stops until another session waits.
- States you can tell apart in white: **near the limit** (from 80 % by default), **limit reached** with the time until
  the reset, an **old reading** (dimmed, with its age), **no data yet**, **not set up**.
- Themes per action: **white** (default, like Stream Dock's built-in knobs), **status** (amber near the limit, red at
  it, blue for a waiting session) and **accent** (blue bars).
- Works however you use Claude:
  - **Claude Code in a terminal** (Windows, WSL, macOS, Linux): the status line bridge, or the mod.
  - **The VS Code extension and the desktop app's Code tab**: the mod (they do not run status line commands). For
    the desktop app's **WSL sessions**, install the mod inside WSL.
  - **Dev containers** (VS Code, started from WSL, macOS or Linux): the mod, once the project's container mounts the
    inbox (below).
  - **The desktop app's chat, claude.ai, the mobile app**: their use counts toward the same plan windows, and shows
    up with the next Claude Code reading.
- **No network, no credentials**: the plugin never reads your Claude sign-in, API keys or cookies, and sends
  nothing anywhere. It reads small files that the bridge and the mod write into its own folder.
- `claude-monitor`, a command line for Windows, macOS and Linux: what the plugin would show, and an installer for the
  status line bridge that shows the change and asks first.

![Usage key faces](docs/images/key-states.png)

![Sessions key](docs/images/sessions-states.png)

## Requirements

- MiraBox Stream Dock on Windows 10/11 or macOS 11 or later; a device with keys, and an N4 Pro (or another model with
  knobs) for the knob. The plugin was built for the N4 Pro: keys 144x144, one control-bar segment 176x112.
- Claude Code, signed in with a **Pro, Max or Ultra** plan: Claude Code's documentation names those plans for the
  plan's windows (a Team plan seat reported them too in testing), and they come only after its first answer in a
  session. Costs are Claude Code's estimates at list prices, not your bill.
- The status line bridge needs a POSIX shell (Linux, WSL, macOS, Git Bash) or Windows PowerShell 5.1 (Windows).
- The mod needs a Claude Code version with mods (2.1.287 or later in the terminal; the VS Code extension 2.1.299 or
  later). The desktop app does not bring plugins installed on Windows into its WSL sessions: for those, install the
  mod inside WSL (below). Its SSH sessions are not supported (the remote machine cannot reach the inbox). A dev
  container reaches the inbox only through a mount (below).

## Install

### 1. The plugin

1. Download `com.unotakashi.claudemonitor.sdPlugin.zip` from the [latest release](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/releases/latest).
2. Quit Stream Dock completely (right-click the tray icon, Quit).
3. Unzip into the plugins folder:
   - Windows: `%APPDATA%\HotSpot\StreamDock\plugins\`
   - macOS: `~/Library/Application Support/HotSpot/StreamDock/plugins/`. The binary is not signed by Apple, so macOS
     keeps the download's quarantine flag and refuses to start it; clear the flag once:
     `xattr -dr com.apple.quarantine ~/Library/Application\ Support/HotSpot/StreamDock/plugins/com.unotakashi.claudemonitor.sdPlugin`.
     The macOS build runs on Apple silicon (arm64) only.
4. Start Stream Dock and drag the actions from the "Claude Monitor (Unofficial)" group onto keys or knobs. They show
   "SET UP" until a bridge has written something.

### 2. A bridge (one or both)

The plugin reads its **inbox**, a folder of its own: `%LOCALAPPDATA%\ClaudeMonitorStreamDock\inbox` on Windows,
`~/Library/Application Support/ClaudeMonitorStreamDock/inbox` on macOS. Claude Code in **WSL** writes into the
Windows inbox through `/mnt/c/...`. `claude-monitor inbox` prints the right folder for where you run it.

**Status line bridge** (Claude Code in a terminal). Download the command line for the system where Claude Code runs
(the `claude-monitor-*` archive of the release: Windows, macOS, or Linux for WSL), then:

```bash
claude-monitor bridge install      # shows what changes in ~/.claude/settings.json, asks, keeps a backup
claude-monitor bridge show         # installed? which inbox? which status line it passes the JSON on to
claude-monitor bridge uninstall    # puts your previous status line back
```

The installer copies two small scripts into `~/.claude/claude-monitor/` and sets Claude Code's `statusLine` to the
bridge. If you already have a status line, it stays: the bridge saves the JSON and passes it on to your command
through a pipe. Without a status line of your own, the bridge prints nothing (an empty status line). On Windows it
uses the shell Claude Code runs status lines in: Git Bash when installed, else Windows PowerShell (there, a status
line command with `;`, `&&`, `||` or `|` must first go into a script file). Use `--config-dir` for another Claude Code
configuration folder (`CLAUDE_CONFIG_DIR`), `--inbox` for another folder, `--shell` to choose the shell.

**Companion mod** (the terminal, the VS Code extension, the desktop app's Code tab; also needed for the sessions key).
In Claude Code, on each system where Claude Code runs (Windows, and WSL if you use Claude Code there too):

```bash
claude plugin marketplace add Uno-Takashi/MiraBox-Claude-Monitor-Plugin
claude plugin install streamdock-usage-bridge@claude-monitor-unofficial
```

When Claude Code asks for the **inbox folder** (or later in `/config`), paste the absolute path `claude-monitor mod`
prints on that machine (in WSL: the Windows folder under `/mnt/c`). A path that is not absolute is not used. Leave it empty to use the folder `claude-monitor bridge install` recorded, or the
Windows inbox when Claude Code runs on Windows. The mod's code is [companion/hooks/register.js](companion/hooks/register.js):
it hooks four session events and writes one small file per session; it never reads prompts, messages or files.

**WSL** (a terminal there, VS Code connected to WSL, the desktop app's WSL sessions): Claude Code in WSL reads WSL's
own `~/.claude`, not Windows', so run both commands **inside WSL**. Run `claude-monitor bridge install` in WSL first:
the mod in WSL finds the Windows inbox (`/mnt/c/...`) in the `bridge.json` it records, so you can leave the inbox
option empty. The desktop app's WSL sessions run no status line command, so there only the mod reports. When you use
Claude Code in WSL only through the desktop app, `claude` may not be on the path in WSL: install Claude Code in WSL
to run the two commands. Sessions that were already open load the mod after `/reload-plugins` or a restart.

**Dev containers** (VS Code's "Reopen in Container", started from WSL, macOS or Linux): a container does not see the
inbox (in WSL it is the Windows folder under `/mnt/c`). When the project's container mounts your `~/.claude`, the mod
installed there runs inside it too; let the container mount the inbox as well:

1. Where the containers start (in WSL, not inside a container), once: `claude-monitor devcontainer link`. It shows
   the change, asks, and makes `~/.claude/claude-monitor/inbox` a symbolic link to the inbox the mod uses there: a
   path that reads the same on every machine, so a project can name it.
2. In each project's `.devcontainer/devcontainer.json`, add the lines `claude-monitor devcontainer show` prints
   (merged into an `initializeCommand`, `mounts` or `containerEnv` the file already has), then rebuild the
   container:

   ```jsonc
   "initializeCommand": "mkdir -p \"${localEnv:HOME}/.claude/claude-monitor/inbox\"",
   "mounts": ["source=${localEnv:HOME}/.claude/claude-monitor/inbox,target=/mnt/claude-monitor-inbox,type=bind"],
   "containerEnv": {"CLAUDE_MONITOR_INBOX": "/mnt/claude-monitor-inbox"}
   ```

Docker mounts the folder the link points at; the mod in the container writes there because `CLAUDE_MONITOR_INBOX`
wins over the host's `bridge.json`, so keep the mod's inbox option empty (it would win over both). The
`initializeCommand` keeps the container starting for people without the link: they get an empty folder. The container
sees the inbox folder only, not the rest of the drive; it can read the readings there (status line files hold working
folders and session names) and could write some, which adds little to a mounted `~/.claude`. Only the mod reports from
a container: the status line command installed on the host names the host's home folder, which the container does not
have, so a terminal in the container shows no status line.

Update: quit Stream Dock, replace the plugin folder, start Stream Dock; `claude plugin update streamdock-usage-bridge@claude-monitor-unofficial` updates the mod.

Uninstall: `claude-monitor devcontainer unlink` (if you made the link: a link to a deleted inbox stops dev containers
that mount it from starting), `claude-monitor bridge uninstall`, `claude plugin uninstall streamdock-usage-bridge`,
quit Stream Dock, delete the `com.unotakashi.claudemonitor.sdPlugin` folder and the inbox folder, start Stream Dock.

## Usage

| Action | Where | Shows | Press | Turn |
|---|---|---|---|---|
| Claude Usage (knob) | knob, control bar | one meter: share, time to reset, the other window, pace bar | read again | next / previous meter (stops at the ends) |
| Claude Usage (key) | key | the same on a key face | next meter (wraps around) | - |
| Claude Code Sessions (key) | key | working / idle / waiting for you, with a count | acknowledge the waiting sessions | - |

### Settings

| Setting | Values | Default | Applies to |
|---|---|---|---|
| Meter | 5-hour window, weekly window, context of the session used last, today's estimated cost | 5-hour window | usage knob and key (turning or pressing changes it too) |
| Near limit | from 50, 60, 70, 80 or 90 % | 80 % | usage knob and key |
| Colours | white, status, accent | white | every action |

The settings page also shows where the inbox is and how fresh each bridge's last reading is.

### What the meters mean

- **5-hour / weekly**: Claude Code's `rate_limits` (status line) or `rateLimits` (mod): the share of the plan's
  window used, 0 to 100 %, and when it resets. The windows are shared by every Claude surface, so readings from all
  sessions are combined: the latest window, its highest share (usage only grows within a window). This assumes every
  environment is signed in with **one Claude account**; with different accounts (say Windows and WSL), the plugin
  shows the higher share of each window, not each account's. A window that has
  reset is dropped until the next reading. A share not measured again for 15 minutes is dimmed and shows its age;
  the time until the reset stays correct.
- **Context**: how full the context window of the most recently active session is.
- **Today**: the estimated cost of the sessions read since local midnight (each session's latest total). For a
  subscription this is what the usage would cost at API list prices, not what you pay.

## How it works

```
Claude Code (terminal) --status line JSON--> bridge.sh / bridge.ps1 --+
Claude Code (VS Code, desktop, terminal) --mod events--> the mod -------+--> inbox folder --> the plugin --> Stream Dock
```

The status line bridge saves Claude Code's status line input (the documented JSON it gives every status line command)
as `<inbox>/statusline/<environment>--<session>.json`. The mod writes `<inbox>/mod/<session>.json` with the plan
windows, the session's cost, context and state. The plugin reads both folders every 2 seconds while one of its
actions is on screen, only the fields it needs, and deletes files older than a day. Details:
[docs/service.md](docs/service.md).

## Command line

```bash
claude-monitor status [--inbox DIR] [--json]    # what the plugin would show now
claude-monitor inbox                            # the folder the bridges here write to
claude-monitor mod                              # how to install the companion mod
claude-monitor bridge show|install|uninstall [--config-dir DIR] [--yes]
claude-monitor devcontainer show|link|unlink [--config-dir DIR] [--yes]   # let dev containers reach the inbox
claude-monitor --simulator waiting status       # try it without Claude Code (also CLAUDE_MONITOR_SIMULATOR)
```

Exit codes: 0 done, 1 error (a broken settings file, an unsafe path), 2 usage, 3 not confirmed (nothing changed).
Scenarios: `normal`, `near-limit`, `limit`, `waiting`, `stale`, `empty`, `not-configured`.

## Troubleshooting

| Problem | Fix |
|---|---|
| The actions do not appear | Restart Stream Dock; it reads new plugins only at start-up. |
| "SET UP" | No bridge has written into the inbox yet: install the bridge or the mod, then use Claude Code once. `claude-monitor status` shows what the inbox holds. |
| "NO DATA" for the 5-hour window | Claude Code reports the windows only for Pro, Max and Ultra plans and only after its first answer in a session; a window that has reset waits for the next reading. |
| The VS Code extension or the desktop app does not update the knob | They do not run status line commands: install the companion mod. |
| Claude Code in WSL updates nothing | The bridge must write into the Windows inbox: reinstall with `claude-monitor bridge install` from inside WSL (it finds `/mnt/c/...`), or set the mod's inbox to what `claude-monitor mod` prints. The mod must be installed inside WSL (a mod installed on Windows does not run there), and the desktop app's WSL sessions report only through the mod. |
| Claude Code in a dev container updates nothing | The container must mount the inbox: run `claude-monitor devcontainer link` where the containers start (in WSL), add the lines `claude-monitor devcontainer show` prints to the project's `devcontainer.json`, rebuild the container, and keep the mod's inbox option empty. The container must also mount the `~/.claude` where the mod is installed. Only the mod reports from there: the status line command names the host's home folder. |
| A dev container does not start: `mkdir: cannot create directory '.../claude-monitor/inbox': File exists` | The link points at an inbox that is gone: `claude-monitor devcontainer link` makes the inbox again, `claude-monitor devcontainer unlink` removes the link. |
| The sessions key says "NO DATA" | It needs the companion mod. |
| The mod is installed but writes nothing | Claude Code shows no error when it refuses a mod's code. Start it once with `claude --debug` and look in the debug log for a line with `streamdock-usage-bridge` and `did not load`; if there is one, update the mod (`claude plugin update streamdock-usage-bridge@claude-monitor-unofficial`) or report the line in an issue. |
| Your own status line broke | `claude-monitor bridge uninstall` restores it, and every change left a `settings.json.claude-monitor-<time>.bak`. Under Windows PowerShell (no Git Bash), non-ASCII text passed on to your command may be changed by PowerShell's pipe. |
| "has ;, &&, \|\| or \| in it" on Windows | Claude Code runs your status line in PowerShell there: put your command into a script file and make that the status line, or pass `--shell posix` if Claude Code runs Git Bash. |
| A session that crashed still shows as working | Busy or waiting states the mod has not updated for 3 hours count as idle; files older than a day are removed. |
| Anything else | `logs/plugin.log` in the plugin folder (counts and states only, no prompts). |

## Untested

- macOS: built and smoke-tested by CI, not tried on a Mac. To test it, follow
  [docs/testing-macos.md](docs/testing-macos.md) and send back the results.
- The real Claude Code side, partly. Tried on Windows 11 with WSL (2026-12-24, Claude Code 2.1.355): the mod in the
  desktop app's WSL sessions (installed inside WSL) and in a Windows session wrote the plan windows, cost, context
  and state into the Windows plugin's inbox, and the plugin ran with the usage knob placed. The installed status
  line commands write the inbox when given status line input. Not tried yet: the status line in a live terminal
  session, the VS Code extension, and macOS. Whether the desktop app's Code tab runs status line commands is not
  documented; its WSL sessions ran none here.
- Dev containers, partly. Checked offline on Windows 11 with Docker Desktop (2026-12-24): Docker follows the link to
  a folder on the Windows drive, and Claude Code 2.1.353 in a throwaway container of a VS Code dev container image,
  with a `~/.claude` installed under another home folder mounted, loaded the mod and wrote its record through the
  mount. Not tried yet: a VS Code session in a rebuilt dev container, Docker Engine without Docker Desktop, and macOS.

## Safety and privacy

- No network requests, no credentials: the plugin, the bridge and the mod never read `~/.claude/.credentials.json`,
  the macOS Keychain, browser cookies or API keys, and never call Anthropic or claude.ai.
- The status line JSON the bridge saves is the same data Claude Code gives every status line script (it includes
  the working folder and the session's name); it stays in the plugin's inbox on your machine and is deleted after a
  day. The plugin reads only the usage fields. The mod writes only numbers, states and the model name.
- Only `claude-monitor bridge install` / `uninstall` change Claude Code's settings, after showing the change and
  asking, with a backup. Details: [docs/service.md](docs/service.md), feasibility and terms:
  [docs/feasibility.md](docs/feasibility.md).

## Development

See [docs/development.md](docs/development.md). Coding agents: [AGENTS.md](AGENTS.md). Design decisions:
[docs/design.md](docs/design.md).

## License

[MIT](LICENSE). Parts of the plugin runtime are derived from the MiraboxSpace StreamDock-Plugin-SDK (MIT); its notice
and the licences of the packages bundled in the binaries are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Not affiliated with or endorsed by Anthropic or MiraBox.
