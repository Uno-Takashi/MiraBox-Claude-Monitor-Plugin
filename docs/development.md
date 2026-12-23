# Development

## Set-up

This is Claude Monitor (Unofficial) for MiraBox Stream Dock: the plugin, its command line and the companion Claude
Code mod. The project uses [uv](https://docs.astral.sh/uv/) and Python 3.12 (`.python-version`: 3.12.16); the mod
is plain JavaScript tested with Node.js 22 or later.

```bash
uv sync                      # create .venv with the runtime and dev dependencies
uv run pytest -q             # all tests with branch coverage (fails under 99 %), incl. end-to-end runs
uv run ruff check .          # lint
uv run ruff format .         # format
node --test "companion/test/*.test.mjs"   # the mod's tests, with a fake Claude Code
```

The tests need no Claude Code, no network and no real configuration. They use:

- `tests/factories.py`: made-up readings, a status line input as Claude Code documents it, a mod record;
- `tests/application/fakes.py`: `FakeInbox`, `FakeClock`, `ManualScheduler`, `HeldJobs` (a task runner that keeps jobs
  until the test runs them), `ListLog`;
- temporary folders for every inbox and every Claude Code configuration folder (the CLI tests set
  `CLAUDE_MONITOR_INBOX` and `CLAUDE_CONFIG_DIR` to them);
- `tests/e2e/test_e2e.py`: the real `main.py` against a fake Stream Dock (`websockets`), once on a simulated inbox and
  once on a temporary inbox folder;
- `tests/test_companion_contract.py`: the mod's own `buildRecord` (run with Node.js) read by the Python parser.

Never point a test or a manual try at the real `~/.claude`: use `--config-dir` and `--inbox` on temporary folders.

### Dev Container

`.devcontainer/` sets up the same environment in a container (uv, Python, Node.js, gh, Claude Code, rtk), with the
host's `~/.claude` and `~/.config/gh` mounted so Claude Code and gh stay signed in. It also mounts
`~/.claude/claude-monitor/inbox` at `/mnt/claude-monitor-inbox` and sets `CLAUDE_MONITOR_INBOX` to it, so the
companion mod in the container's Claude Code sessions reports to the plugin: after `claude-monitor devcontainer link`
on the host that is the real inbox, without it an empty folder. `CLAUDE_MONITOR_SIMULATOR=normal` keeps the plugin and
the command line on the simulated inbox. Careful: `~/.claude` in the container is the host's configuration, so try
the bridge installer and the link only with `--config-dir` (and `--inbox`) on temporary folders.

### Maintenance and releases

`.claude/skills/maintenance/SKILL.md` is the runbook for periodic maintenance (security fixes first, then the Dev
Container, the pinned GitHub Actions, Python and the dependencies, and the upstream sources: the MiraboxSpace SDK and
Claude Code's status line, mods and legal pages). `.claude/skills/release/SKILL.md` is the runbook for publishing a
version. Claude Code runs them as `/maintenance` and `/release`; they ask before anything public happens.

## Layers and the dependency rule

```
domain  <-  application  <-  adapters  <-  composition roots (sources.py, main.py, adapters/cli/app.py)
```

`tests/test_architecture.py` parses every module's imports and fails when an inner layer imports an outer one, when
the domain or the application imports anything outside a small standard-library list, when render imports the
domain or the application, or when any module imports a network client. AGENTS.md describes each module.

## Layout

```
.
├── main.py, main.spec             the plugin's entry point and PyInstaller build (ClaudeMonitor[.exe])
├── cli.py, cli.spec               the command line's entry point and build (claude-monitor[.exe])
├── src/claude_monitor/            domain, application, adapters, composition roots
├── com.unotakashi.claudemonitor.sdPlugin/   manifest, property inspector, static images
├── companion/                     the Claude Code mod (hooks/register.js, .claude-plugin/plugin.json, test/)
├── .claude-plugin/marketplace.json   the marketplace Claude Code installs the mod from
├── design/                        icon and control-bar sources (design/final: the chosen icons)
├── docs/                          feasibility, plan, design, service reference, this file, macOS test procedure
├── scripts/                       images, screenshots, packaging, licence texts, smoke tests
├── packaging/licenses/            licence texts the build environment does not ship
└── tests/                         by layer, end to end, architecture, versions, packaging, workflows
```

## Running on a simulated inbox

`CLAUDE_MONITOR_SIMULATOR` names a scenario (`normal`, `near-limit`, `limit`, `waiting`, `stale`, `empty`,
`not-configured`; `1` is `normal`; empty, `0` or `off` reads the real inbox; anything else is refused):

```bash
uv run python cli.py --simulator near-limit status
CLAUDE_MONITOR_SIMULATOR=waiting node <skill>/scripts/fake-streamdock.mjs --plugin-dir com.unotakashi.claudemonitor.sdPlugin -- uv run python main.py
```

To feed a real-looking status line by hand, write a JSON file into a temporary inbox and point the command line at
it: `uv run python cli.py status --inbox /tmp/inbox` (see `docs/service.md` for the fields).

## The command line

`src/claude_monitor/adapters/cli/app.py`; `uv run python cli.py --help`. The installer is
`adapters/bridge/installer.py`: `plan_install` / `plan_uninstall` compute the change without writing, the command line
prints `describe()` and asks, then `apply()` writes (backup, scripts, `bridge.json`, `settings.json`, each atomically).

## The companion mod

`companion/hooks/register.js` exports `register(on, options)` (the hooks) and the pure helpers `buildRecord`,
`resolveInbox` and `environmentName`, which `companion/test/register.test.mjs` tests with a fake `$`. The record
format is "format 1" in `docs/service.md`; change the parser, the mod and the contract test together.

Claude Code reads the module's source before it runs it, and loads none of it when one rule is broken; the session
shows no error, only the debug log (`claude --debug`) says `hooks module did not load`. So every hook is a function
literal at its `on("<event>", ...)` (not a call that returns one), `$` is handed only to functions declared at the top
of the file (the helpers take the state of one `register()` call as an argument instead of closing over it), and
`$.noun.method` is only called, never read as a value (`typeof $.session.surfaces` is refused: try the call and
catch). The fake `$` of the tests cannot see these rules: `claude plugin validate ./companion` checks them, and CI
runs it, with `claude plugin validate .` for the marketplace, on the Claude Code version `test.yml` pins:

```bash
tmp="$(mktemp -d)"   # a temporary HOME: no sign-in and no real configuration is needed
HOME="$tmp" CLAUDE_CONFIG_DIR="$tmp/.claude" npx -y "@anthropic-ai/claude-code@<pinned version>" plugin validate ./companion
```

To try the mod in Claude Code without installing it (only when you mean to, and not in the user's real sessions
unless they ask): `claude --plugin-dir ./companion` loads it for one session.

## Building

PyInstaller cannot cross-compile: build each executable on the system it is for (or let CI do it).

The plugin (Windows and macOS):

```bash
uv sync --frozen
uv run --frozen pyinstaller --noconfirm main.spec      # dist/ClaudeMonitor.exe on Windows, dist/ClaudeMonitor on macOS
uv run --frozen python scripts/exe_smoke.py              # the end-to-end tests against the binary
uv run --frozen python scripts/licenses.py --platform windows-x86_64 --build build/main --build build/cli \
    --out dist/THIRD_PARTY_LICENSES-windows-x86_64.txt   # the full licence texts of what the binaries bundle
uv run --frozen python scripts/package.py plugin --win dist/ClaudeMonitor.exe \
    --licenses dist/THIRD_PARTY_LICENSES-windows-x86_64.txt   # and/or --mac dist/ClaudeMonitor, with its licences
```

The command line (Windows, macOS, Linux):

```bash
uv run --frozen pyinstaller --noconfirm cli.spec        # dist/claude-monitor (dist\claude-monitor.exe on Windows)
uv run --frozen python scripts/cli_smoke.py            # the binary on the simulator and on temporary folders
uv run --frozen python scripts/licenses.py --platform linux-x86_64 --build build/cli --out dist/THIRD_PARTY_LICENSES-linux-x86_64.txt
uv run --frozen python scripts/package.py cli --binary dist/claude-monitor --platform linux-x86_64 \
    --licenses dist/THIRD_PARTY_LICENSES-linux-x86_64.txt
```

`scripts/licenses.py` reads what PyInstaller bundled from its tables of contents and writes the name, exact version
and full licence text of each part; it fails when anything bundled has no licence text. Nothing bundled is under the
LGPL (the Linux command line bundles only Python's own libraries), so no source packages are attached to releases.

From WSL, build the Windows binaries with the Windows uv on a Windows-side clone, for example:

```bash
git clone --branch <branch> /home/<you>/MiraBox-Claude-Monitor-Plugin /mnt/c/Users/<you>/source/MiraBox-Claude-Monitor-Plugin
cd /mnt/c/Users/<you>/source/MiraBox-Claude-Monitor-Plugin
/mnt/c/.../uv.exe sync --frozen && /mnt/c/.../uv.exe run --frozen pytest -q
/mnt/c/.../uv.exe run --frozen pyinstaller --noconfirm main.spec && /mnt/c/.../uv.exe run --frozen python scripts/exe_smoke.py
```

To try a build in Stream Dock (only when you mean to): quit Stream Dock, unzip the plugin zip into its plugins folder
(Windows `%APPDATA%\HotSpot\StreamDock\plugins\`, macOS `~/Library/Application Support/HotSpot/StreamDock/plugins/`),
start Stream Dock. New actions and manifest changes are read only at start-up.

## Images

`scripts/make_images.py` draws everything in `com.unotakashi.claudemonitor.sdPlugin/static/img` (the icons from
`adapters/render/icons.py`, which follows `design/final/*.svg`, and the pictures before the first reading), and
`scripts/screenshots.py` draws `docs/images` from the simulator's scenarios at a fixed time. Run both after changing
`src/claude_monitor/adapters/render/` and commit the results; CI fails when they are out of date. The design sheets
in `docs/design/` come from the skill's `svg-tools.mjs` (see `docs/design.md`).

## Releasing

1. Update the version in `pyproject.toml`, `com.unotakashi.claudemonitor.sdPlugin/manifest.json`,
   `src/claude_monitor/_version.py`, `companion/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json`
   (`tests/test_versions.py` checks they agree; `uv lock`), and add a section to `CHANGELOG.md`.
2. Merge, then tag and push: `git tag -a vX.Y.Z -m vX.Y.Z && git push origin vX.Y.Z`.
3. The release workflow runs the checks again, builds the plugin on Windows and macOS and the command line on
   Windows, macOS and Linux, checks the tag against the versions, assembles the plugin zip, and publishes a GitHub
   release with the files, `SHA256SUMS.txt` and build provenance attestations, using the CHANGELOG section as the
   notes. The companion mod is not a release file: Claude Code installs it from the repository's marketplace.
4. Check the release: `sha256sum -c SHA256SUMS.txt` on a download, and
   `gh attestation verify <file> --repo Uno-Takashi/MiraBox-Claude-Monitor-Plugin`.

The full checklist is the release skill (`.claude/skills/release/SKILL.md`).
