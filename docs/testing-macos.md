# Testing on macOS

**Status: plan.** The plugin is not built yet. Step 13 of the build fills in the release link, the exact file
names and the settings snippet, and confirms the steps against the code. Nothing here has been tried on a Mac.

The Claude Monitor plugin (unofficial, not affiliated with Anthropic) will be built for macOS by CI only; the
developer has no Mac. This procedure lets you test it later on your own Mac. It takes about 30 minutes and
changes only:

- Stream Dock's plugins folder;
- the plugin's own data folder;
- the two bridge entries it asks you to add to Claude Code's settings, which you remove again at the end.

## What you need

- A Mac with Apple silicon. The CI build is arm64; an Intel build is decided in step 14.
- macOS 11 or later.
- MiraBox Stream Dock (note its version from the About window) and an N4 Pro (or a keys-only device for the key
  tests).
- Claude Code installed and signed in with a Pro, Max or Ultra plan: `claude --version` works in Terminal.
- Optional:
  - the VS Code extension and the Claude desktop app, for the per-client checks;
  - an Admin API key of a Claude Console organization, for the Admin API source.
- The plugin never reads your Claude sign-in. It lives in the macOS Keychain, and the plugin does not touch the
  Keychain. If macOS ever asks to let the plugin use a Keychain item, deny it and report it: that would be a bug.

## Install

1. Download `com.unotakashi.claudemonitor.sdPlugin.zip` from the release page (link added in step 14).
2. Quit Stream Dock completely: menu bar icon, Quit.
3. Unzip into `~/Library/Application Support/HotSpot/StreamDock/plugins/`. That path comes from MiraBox's
   documentation and is not verified on a Mac; if Stream Dock does not list the plugin, report where its plugins
   folder actually is.
4. Clear the quarantine flag, or macOS refuses to start the unsigned binary:
   `xattr -dr com.apple.quarantine ~/Library/Application\ Support/HotSpot/StreamDock/plugins/com.unotakashi.claudemonitor.sdPlugin`
5. Back up your Claude Code settings: `cp ~/.claude/settings.json ~/.claude/settings.json.before-claude-monitor`
   (skip this if the file does not exist).
6. Add the status line and hook bridge entries the README gives (snippet added in step 13), or let the plugin's
   setup helper add them when it asks. An existing status line of yours is kept and chained.
7. Start Stream Dock.

## Steps and expected results

| # | Do | Expected |
|---|---|---|
| 1 | Open Stream Dock's action list | A "Claude Monitor" group with the usage knob, usage key and sessions key |
| 2 | Drag the usage knob onto a knob (N4 Pro) before using Claude Code | The control bar shows `--` and "NO DATA" (or "SET UP" if the bridge is missing) |
| 3 | In Terminal, start `claude` and send one short prompt | Within 5 seconds of the answer, the knob shows the 5-hour share and the time until the reset; `/usage` in the same session shows the same share (rounded) |
| 4 | Turn the knob one tick right, then left | The weekly window, then the 5-hour window again; at the first meter, a left turn does nothing |
| 5 | Press the knob | The values refresh (no visible change is fine) |
| 6 | Drag the usage key onto a key, press it twice | The key shows the 5-hour meter, then the next meters, and wraps around |
| 7 | Drag the sessions key onto a key, ask Claude in Terminal to run a shell command that needs approval | While Claude works: the "working" picture; at the approval prompt: the "waiting" picture and the badge on the usage controls |
| 8 | Press the sessions key | The highlight stops until another session waits |
| 9 | Answer the prompt, wait for the end of the turn, quit `claude` | The sessions key returns to idle (or shows no sessions) |
| 10 | Optional: repeat step 3 in the VS Code extension's panel | With the companion mod (if built), the knob updates as in step 3. With the status line bridge alone it does not (the panel does not run the status line); report what you see |
| 11 | Optional: repeat step 3 in the desktop app's Code tab | Report whether the knob updates (unknown for the status line; expected with the mod) |
| 12 | Optional: chat in the desktop app or claude.ai only | No change until the next Claude Code reading (expected); with the `/usage` source enabled, the next press updates the share |
| 13 | Open the action's settings, switch the theme to "status" | Colours as in `docs/design.md`; `mono` stays the default |
| 14 | Optional: enable the Admin API source, with `ANTHROPIC_ADMIN_KEY` in `credentials.env` next to the binary | Tokens today (about 30 minutes late) and cost this month |
| 15 | Quit Claude Code, wait 15 minutes | The last reading stays, dimmed, with its age |

## If something goes wrong

- The plugin's log:
  `~/Library/Application Support/HotSpot/StreamDock/plugins/com.unotakashi.claudemonitor.sdPlugin/logs/plugin.log`.
  It holds counts and states only, no prompts and no credentials.
- The bridge's files: `~/Library/Application Support/ClaudeMonitorStreamDock/` (planned path).
- Stream Dock's own logs: under `~/Library/Application Support/HotSpot/StreamDock/` (the exact folder is not
  verified on macOS).
- "The binary cannot be opened": repeat install step 4.

## What to send back

- macOS version, Mac model (Apple silicon or Intel), Stream Dock version and device, `claude --version`, your plan
  type (Pro, Max or Ultra).
- For each step: OK or not OK, and what you saw (a photo of the control bar helps).
- `logs/plugin.log`.

## Uninstall

1. Quit Stream Dock.
2. Delete the `com.unotakashi.claudemonitor.sdPlugin` folder and `~/Library/Application Support/ClaudeMonitorStreamDock/`.
3. Restore `~/.claude/settings.json` from the backup, or remove the plugin's `statusLine` and hook entries.
4. Start Stream Dock.
