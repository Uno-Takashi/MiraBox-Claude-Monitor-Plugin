# AGENTS.md

Guidance for AI coding agents (Claude Code, Codex, Copilot and others) working on this repository.
Humans: see [README.md](README.md) and [docs/development.md](docs/development.md).

## What this is

Claude Monitor (Unofficial): a MiraBox Stream Dock plugin written in Python and packaged with PyInstaller as
`ClaudeMonitor.exe` (Windows) and `ClaudeMonitor` (macOS), plus a command line (`claude-monitor`) and a companion
Claude Code mod (`companion/`, JavaScript). It shows Claude plan usage (the 5-hour and weekly rate-limit windows),
the context and estimated cost of Claude Code sessions, and whether a session waits for the person, on a knob (the
N4 Pro control bar, 176x112) or keys (144x144). The figures come from two official Claude Code extension points: the
status line (a bridge script saves its input JSON) and a mod (`session.measure`, `session.state`). Both write small
files into the plugin's inbox folder; the plugin only reads that folder. **Unofficial; not affiliated with or
endorsed by Anthropic or MiraBox.**

## Commands

```bash
uv sync                                   # set up
uv run pytest -q                          # tests with branch coverage (fails under 99 %); no Claude Code needed
uv run ruff check . && uv run ruff format --check .
node --test "companion/test/*.test.mjs"   # the companion mod's tests (Node.js 22+)
# Claude Code's own check of the mod (its static rules; docs/development.md), in a temporary HOME, the version test.yml pins:
tmp="$(mktemp -d)"; export HOME="$tmp" CLAUDE_CONFIG_DIR="$tmp/.claude"
npx -y "@anthropic-ai/claude-code@<pinned>" plugin validate ./companion   # the mod
npx -y "@anthropic-ai/claude-code@<pinned>" plugin validate .             # the marketplace
uv run python cli.py --simulator waiting status   # the command line on a simulated inbox
uv run python scripts/make_images.py      # after changing adapters/render (static/img)
uv run python scripts/screenshots.py      # regenerate docs/images
```

Building: `uv run pyinstaller --noconfirm main.spec` (the plugin, on Windows or macOS; then `scripts/exe_smoke.py`)
and `uv run pyinstaller --noconfirm cli.spec` (the command line, on Windows, macOS or Linux; then
`scripts/cli_smoke.py`); `scripts/licenses.py` writes the full licence texts of what the binaries bundle and
`scripts/package.py plugin|cli` makes the archives. CI runs the checks (`.github/workflows/test.yml`) and builds
everything (`build.yml`) on pushes to `main` and on pull requests; a `v*` tag runs both again and publishes a release (`release.yml`).

Environment: `.devcontainer/` (on the simulator, `CLAUDE_MONITOR_SIMULATOR=normal`). Periodic maintenance:
`.claude/skills/maintenance/SKILL.md` (`/maintenance`). Publishing a version: `.claude/skills/release/SKILL.md`
(`/release`).

## Layers (Clean Architecture)

`src/claude_monitor/`, with the dependency rule enforced by `tests/test_architecture.py`:

```
domain  <-  application  <-  adapters  <-  composition roots
```

- `domain/` - pure Python, no I/O, threads, clocks or PIL / websocket. `readings` (`Reading`, `RateWindow`,
  `SessionState`, the source and window names), `usage` (the newest reading per window, today's cost, the sessions'
  states, `level`), `meters` (the meters, stepping and wrapping, the settings' values), `text` (durations, ages,
  money), `formats` (the two inbox formats, parsed field by field from decoded JSON).
- `application/` - imports only the domain (and `threading`). `ports` (`Inbox`, `Clock`, `Scheduler`, `Log`,
  `TaskRunner`, `InboxContents`), `snapshot` (the use case: the inbox now, as one `Snapshot`), `monitor`
  (`UsageMonitor`: one shared poller every 2 s while a control is visible, acknowledgement of waiting sessions).
- `adapters/`:
  - `inbox/files.py` - `FileInbox`: reads `<inbox>/statusline/*.json` and `<inbox>/mod/*.json` (size-capped, parsed
    again only when changed, a broken file keeps its last reading), deletes files older than a day.
  - `bridge/` - `scripts` (the status line bridges `bridge.sh` and `bridge.ps1`), `installer` (plan, show the change,
    apply: back up `settings.json`, chain the existing status line, uninstall restores it), `devcontainer` (the link
    `<config>/claude-monitor/inbox` to the inbox that a dev container mounts, and the lines a project needs).
  - `system/` - `clock` (`SystemClock`), `paths` (the inbox per OS, `CLAUDE_MONITOR_INBOX`, the Claude Code
    configuration folder, WSL's view of the Windows inbox through `cmd.exe` and `wslpath`).
  - `simulator/` - named scenarios (`normal`, `near-limit`, `limit`, `waiting`, `stale`, `empty`, `not-configured`)
    and `FixedClock`.
  - `render/` - the pictures from plain view models (`UsagePicture`, `SessionsPicture`; imports no domain or
    application): knob layout A, key face B, the sessions key, the geometric icons (`icons.py`, the geometry of
    `design/final/*.svg`), the themes `mono`, `status`, `accent`.
  - `streamdock/` - `runtime/` (WebSocket, dispatch, `Action`, `Timer`, `Logger`; derived from the MiraboxSpace SDK),
    `actions/` (`UsageKnob`, `UsageKey`, `SessionsKey`; `action_factory(monitor)`), `presenter` (Snapshot ->
    pictures, the property inspector's status).
  - `cli/` - `claude-monitor` (`status`, `inbox`, `mod`, `bridge show|install|uninstall`,
    `devcontainer show|link|unlink`), a second composition root.
- Composition roots: `claude_monitor/sources.py` (the real inbox or a scenario from `CLAUDE_MONITOR_SIMULATOR`),
  `main.py` (the plugin), `adapters/cli/app.py`. The root `main.py` and `cli.py` only put `src` on the path.
- `com.unotakashi.claudemonitor.sdPlugin/`: manifest, property inspector (`usage.html`, `sessions.html`, `pi.js`
  binds `data-setting` selects and shows the `status` answer), images.
- `companion/`: the Claude Code mod (`hooks/register.js`, `.claude-plugin/plugin.json` with the `inbox` option),
  installed from `.claude-plugin/marketplace.json`. Its record format is `domain/formats.py`'s "format 1";
  `tests/test_companion_contract.py` checks both sides agree.

## Rules

- **Dependency rule.** Inner layers never import outer ones. New domain code is pure; new I/O goes into an adapter
  behind a port. `tests/test_architecture.py` must pass; it also forbids network clients anywhere.
- **No network, no credentials.** The plugin, the bridges and the mod make no network request (the plugin's only
  socket is Stream Dock's WebSocket). Never read, print or copy `~/.claude/.credentials.json`,
  `%USERPROFILE%\.claude\.credentials.json`, the macOS Keychain, browser cookies, API keys or any `.env` file. Never
  call `api.anthropic.com/api/oauth/*`, claude.ai endpoints or the Admin API: the user decided against them
  (docs/feasibility.md, "Decisions"), and Anthropic's terms forbid collecting or intermediating Claude.ai tokens.
- **Only the two chosen sources.** Readings come from the status line bridge and the companion mod. Do not add
  transcripts (`~/.claude/projects`), the session registry (`~/.claude/sessions`), `/usage` runs, OpenTelemetry or
  the Admin API without the user deciding so first.
- **Privacy.** Read only the fields `domain/formats.py` lists; never log or display prompts, messages, paths of
  projects or session names. The mod writes only numbers, states and the model name. Logs carry counts and states.
- **The user's Claude Code configuration.** Never change the real `~/.claude/settings.json`, `%USERPROFILE%\.claude`
  or the mods folders, and never install the companion mod for real, unless the user asks and is present: test the
  installer with `--config-dir` on temporary folders (the CLI tests set `CLAUDE_CONFIG_DIR` and
  `CLAUDE_MONITOR_INBOX` to temporary folders). The installer always shows the change, asks, backs up and chains.
- **MiraBox Stream Dock.** Do not copy into its plugins folder, quit it or restart it unless the user asks.
- **Unofficial wording.** Every user-facing description (manifest, property inspector, README, release notes, the
  mod's plugin.json) says it is unofficial and not affiliated with or endorsed by Anthropic. No Anthropic or Claude
  logo, no spark or asterisk shapes, no Anthropic terracotta in the pictures.
- **Language.** Code, comments, docstrings, docs, commit messages and UI strings are in English. Write "MiraBox
  Stream Dock" in prose. Conventional Commits.
- **Style.** Python 3.12, ruff (line length 120). Keep modules small and typed. Actions are registered explicitly in
  `adapters/streamdock/actions/__init__.py` (PyInstaller sees them).
- **Tests.** Organised by layer (`tests/domain`, `tests/application` with the fakes in `tests/application/fakes.py`,
  `tests/adapters/*`, `tests/e2e`), with builders in `tests/factories.py` (made-up values only). Every behaviour change
  comes with tests that need no Claude Code, no network and no real configuration. `uv run pytest -q` (branch
  coverage at least 99 %), ruff and `node --test "companion/test/*.test.mjs"` must pass.
- **Pictures.** Change drawing only in `adapters/render`; regenerate `static/img` and `docs/images` with the scripts
  and commit the PNGs (CI checks they are up to date). `mono` stays the default theme. The icons follow
  `design/final/*.svg`; change both together.
- **Versions.** `pyproject.toml`, `manifest.json`, `src/claude_monitor/_version.py`, `companion/.claude-plugin/plugin.json`
  and `.claude-plugin/marketplace.json` (the entry and `metadata.version`) carry the same version
  (`tests/test_versions.py`); the release workflow checks it against the tag. Add a `CHANGELOG.md` entry for
  user-visible changes. Never rename an action UUID or a setting value after a release.
- **Formats.** A change to what the bridges or the mod write needs the parser (`domain/formats.py`), the mod, the
  contract test and `docs/service.md` changed together; keep old files readable or bump the mod's `format`.

## Gotchas

- Claude Code documents `rate_limits` for Pro, Max and Ultra plans (a Team plan seat reported them too, 2026-12-24),
  and only after the session's first answer; each window may be missing, and a window is dropped once its `resets_at` has passed.
- The VS Code extension and (probably) the desktop app's Code tab do not run status line commands: only the mod
  reports from there. The desktop app's WSL sessions ran no status line command either (2.1.355). The desktop app
  does not bring plugins installed on Windows into its WSL sessions, but Claude Code in WSL loads a mod installed in
  WSL's own `~/.claude` (verified offline with the desktop's WSL-session environment): WSL needs its own install.
  Dev containers see no `/mnt/c`: a project mounts the link `claude-monitor devcontainer link` makes
  (`~/.claude/claude-monitor/inbox`, the same path on every machine) at `/mnt/claude-monitor-inbox` and sets
  `CLAUDE_MONITOR_INBOX` there; the mod in the container (from the mounted `~/.claude`) then writes through it. Docker
  follows the link; a link to a missing folder stops the container from starting, so `link` creates the inbox. The
  host's status line command names host paths: only the mod reports from a container. In this repository's own dev
  container `CLAUDE_MONITOR_INBOX` is that mount, so tests must keep setting temporary inboxes.
- Claude Code writes old figures again (the status line's `refreshInterval`, mode toggles; the mod on a state
  change): never decide what is current by a write time. `Reading.captured_at` is the figures' measure time (the inbox
  keeps it while a status line's figures do not change; the mod writes `measured_at`), `written_at` the write time;
  a window's current reading is its latest reset time's highest share.
- After `/clear` or a resume the process goes on under a new session id and no `session.start` fires: the mod
  rebinds on the next event's `$.session.id()`. `session.end` names the ending session in `e.sessionId`: use that, since
  `$.session.id()` may already answer the next one there.
- The mod's clock is not the plugin's (WSL drifts from Windows): a mod file's write time is its modification time,
  its other times are moved by the same difference (`domain/formats.py`), and waits are acknowledged by identity.
- Claude Code resolves a relative `$.fs` path under the session's working folder: the mod uses only an absolute
  inbox.
- Claude Code checks the mod's source before running it and silently loads none of it when one rule is broken (each
  hook a function literal at its `on(...)`, `$` handed only to top-level functions, `$.noun.method` only called):
  run `claude plugin validate ./companion` after every change to `register.js` (docs/development.md); the tests'
  fake `$` cannot catch it. A plugin name may not start with `claude-` (hence `streamdock-usage-bridge`).
- In a POSIX shell the chained status line is grouped (`| { previous` newline `}`), or a command of several
  statements would lose its input; under PowerShell such a command is refused.
- Claude Code in WSL cannot reach a Windows program at 127.0.0.1 in WSL's default NAT networking: the bridges write
  files into the Windows inbox through `/mnt/c`, which `claude-monitor bridge install` finds with `cmd.exe` and
  `wslpath` (`CLAUDE_MONITOR_INBOX` overrides it).
- Windows PowerShell 5.1 decodes and re-encodes text in pipes: `bridge.ps1` reads and writes raw bytes, but a
  status line command chained after it under PowerShell may get changed non-ASCII text (not under Git Bash).
- On Windows a `NUL` standard input counts as a terminal: the installer then gets no answer and changes nothing.
- Stream Dock must be quit before replacing `ClaudeMonitor.exe`, and reads the manifest only at start-up. The
  packaged plugin has no console (`console=False` on Windows); logs go to `logs/plugin.log` next to the executable.
- `setImage` has no state field, so the actions resend the whole picture when anything changes (and skip identical
  ones). Every poll publishes a snapshot, because the time to the reset and the ages move on.
