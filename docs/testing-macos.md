# Testing on macOS

Claude Monitor (Unofficial) has not been tried on a Mac yet: its macOS binaries are built and smoke-tested by CI
only (the plugin against a fake Stream Dock, the command line on the simulator and temporary folders). This procedure
lets you test it on your own Mac. It takes about 30 minutes. It changes only Stream Dock's plugins folder, the
plugin's inbox folder, and your Claude Code settings through the bridge installer, which you remove again at the
end. Unofficial: not affiliated with or endorsed by Anthropic.

## What you need

- A Mac with Apple silicon (the CI builds are arm64 only), macOS 11 or later.
- MiraBox Stream Dock (note its version from the About window) and an N4 Pro, or a keys-only device for the key tests.
- Claude Code signed in with a Pro, Max or Ultra plan: `claude --version` works in Terminal (2.1.287 or later for
  the mod). Optional: the VS Code extension and the Claude desktop app, for steps 11 and 12.
- From the release (or a CI run's artifacts): `com.unotakashi.claudemonitor.sdPlugin.zip` and
  `claude-monitor-<version>-macos-arm64.tar.gz`.
- The plugin never reads your Claude sign-in, which lives in the macOS Keychain. If macOS ever asks to let the plugin
  or the command line use a Keychain item, deny it and report it: that would be a bug.

## Install

1. Quit Stream Dock completely: menu bar icon, Quit.
2. Unzip the plugin into `~/Library/Application Support/HotSpot/StreamDock/plugins/`. That path comes from MiraBox's
   documentation and is not verified on a Mac; if Stream Dock does not list the plugin, report where its plugins
   folder actually is.
3. Clear the quarantine flag, or macOS refuses to start the unsigned binary:
   `xattr -dr com.apple.quarantine ~/Library/Application\ Support/HotSpot/StreamDock/plugins/com.unotakashi.claudemonitor.sdPlugin`
4. Unpack the command line somewhere on your path and clear its flag too:
   `tar -xzf claude-monitor-*-macos-arm64.tar.gz && xattr -d com.apple.quarantine claude-monitor`
5. Back up your Claude Code settings: `cp ~/.claude/settings.json ~/.claude/settings.json.before-claude-monitor`
   (skip this if the file does not exist; the installer also keeps a backup).
6. Start Stream Dock.

## Steps and expected results

| # | Do | Expected |
|---|---|---|
| 1 | Open Stream Dock's action list | A "Claude Monitor (Unofficial)" group with Claude Usage (knob), Claude Usage (key) and Claude Code Sessions (key) |
| 2 | Drag the usage knob onto a knob | Within 5 seconds the control bar shows "5-HOUR", `--` and "SET UP" (no inbox yet) |
| 3 | `./claude-monitor inbox` | `~/Library/Application Support/ClaudeMonitorStreamDock/inbox` |
| 4 | `./claude-monitor bridge install`, read the plan, answer `y` | It lists `~/.claude/settings.json`, the new `statusLine`, the backup; then "Done." |
| 5 | Start `claude` in Terminal and send one short prompt | Within 5 seconds of the answer the knob shows the 5-hour share, a clock and the time until the reset, and the weekly share; `/usage` in the same session shows the same shares (rounded down) |
| 6 | Turn the knob one tick right, then two left | WEEKLY, then 5-HOUR; at the first meter a left turn does nothing |
| 7 | Press the knob | The picture stays or refreshes (no error) |
| 8 | Drag the usage key onto a key, press it four times | 5-HOUR, WEEKLY, CONTEXT, TODAY (`~$...` estimated), back to 5-HOUR |
| 9 | Open the usage key's settings, choose Colours: Status | The bar turns amber above the "Near limit" threshold (try 50 % if your share is low); white again with "White" |
| 10 | Install the mod: in Claude Code, `/plugin marketplace add Uno-Takashi/MiraBox-Claude-Monitor-Plugin`, then `/plugin install streamdock-usage-bridge@claude-monitor-unofficial`; leave the inbox empty (it uses the folder from step 4) | The plugin installs; `./claude-monitor status` lists a `mod` reading after your next prompt |
| 11 | Drag the sessions key onto a key; ask Claude in Terminal to run a shell command that needs your approval | While Claude works: three squares and "1 BUSY"; at the approval prompt: the exclamation mark and "1 WAITING", and a badge on the usage knob |
| 12 | Press the sessions key, then answer the prompt | The exclamation mark goes (the caption still says "1 WAITING" until you answer); after the turn: "1 IDLE" |
| 13 | Optional: repeat step 5 in the VS Code extension's panel and in the desktop app's Code tab | The knob updates through the mod (the status line bridge does not run there) |
| 14 | Optional: chat only in the desktop app or on claude.ai | No change until the next Claude Code reading (expected) |
| 15 | Quit Claude Code and wait 16 minutes | The values dim and the caption shows their age ("16 MIN AGO"); the time until the reset keeps counting down |

## If something goes wrong

- The plugin's log:
  `~/Library/Application Support/HotSpot/StreamDock/plugins/com.unotakashi.claudemonitor.sdPlugin/logs/plugin.log`.
  It holds counts and states only, no prompts and no credentials.
- What the plugin reads: `./claude-monitor status --json`, and the files in the inbox folder from step 3.
- The bridge: `./claude-monitor bridge show`.
- Stream Dock's own logs: under `~/Library/Application Support/HotSpot/StreamDock/` (the exact folder is not verified
  on macOS).
- "The binary cannot be opened": repeat install step 3 (or 4 for the command line).

## What to send back

- macOS version, Mac model, Stream Dock version and device, `claude --version`, your plan type (Pro, Max or Ultra).
- For each step: OK or not OK, and what you saw (a photo of the control bar helps).
- `logs/plugin.log` and the output of `./claude-monitor status --json`.

## Uninstall

1. `./claude-monitor bridge uninstall` (your previous status line comes back), and in Claude Code
   `/plugin uninstall streamdock-usage-bridge`.
2. Quit Stream Dock, delete the `com.unotakashi.claudemonitor.sdPlugin` folder and
   `~/Library/Application Support/ClaudeMonitorStreamDock/`, start Stream Dock.
3. Compare `~/.claude/settings.json` with your backup from install step 5.
