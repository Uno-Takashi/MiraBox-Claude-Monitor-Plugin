---
name: maintenance
description: Periodic maintenance of this repository. Fixes known vulnerabilities first, then updates the Dev Container, the GitHub Actions (pinned to commit SHAs) and the Node.js version CI uses, Python and the uv dependencies, fixes the code when an update breaks it, checks the upstream sources (Claude Code's status line documentation, the mods API types, Anthropic's legal page, the MiraboxSpace SDK) for changes, and merges small pull requests once CI is green. Asks whether to publish a patch release afterwards. Use when asked for "maintenance", "update the dependencies", "security patches", "upgrade", or when called by bulk-maintenance.
---

# maintenance — security fixes, dependency and toolchain updates

Read [AGENTS.md](../../../AGENTS.md) first; its rules (Claude Code safety, unofficial wording, English, tests, images,
versions) apply here.

- Working directory `<W>` is `.maintenance/` at the repository root (git-ignored): notes, logs, worktrees.
- `<D>` is today's date (`date +%F`), used in branch names.
- **Ask** only where this file says **ask** (`AskUserQuestion`; when running as a bulk-maintenance subagent,
  stop there and return the question as "waiting for the user"). Decide everything else yourself and explain
  the decision in the pull request.
- Small pull requests, one per section below (§2–§5), Conventional Commits, never push to `main` directly.
  Always branch from a fresh `origin/main` (`git fetch origin` first).
- **Merging**: once every CI check is green, merge with `gh pr merge --merge`. Never merge red or undecided PRs.
- Only use versions published at least a day ago (`exclude-newer = "1 day"` in `pyproject.toml`, Dependabot
  `cooldown`).
- **Claude Code**: a container or CI has no Claude Code data, and none is needed. Never change the real Claude Code
  configuration (`~/.claude`, `%USERPROFILE%\.claude`; in the Dev Container `~/.claude` is the host's): try
  `claude-monitor bridge install|uninstall` only with `--config-dir` on a temporary folder, and never with the real
  one unless the user is there and agreed (§7). Never read Claude's sign-in, send a prompt or start a session. The
  simulator (`CLAUDE_MONITOR_SIMULATOR=normal`, other scenarios in `adapters/simulator/scenarios.py`) and temporary
  inbox folders (`CLAUDE_MONITOR_INBOX`) cover everything else.

## 1. Prepare

1. `git status` must be clean on `main`; `git pull --ff-only`. If not clean, **ask** (do not touch it).
2. `mkdir -p .maintenance`.
3. Record the current state in `<W>/before.md`: `uv --version`, `uv run python --version`, `.python-version`,
   `uv tree --outdated --depth 1`, `node --version`, the `node-version` and `CLAUDE_CODE_VERSION` in
   `.github/workflows/test.yml`, the feature
   versions in `.devcontainer/devcontainer-lock.json`, every `uses:` line in `.github/workflows/*.yml`, the SDK
   commit named in `THIRD_PARTY_NOTICES.md`, and the date of the last upstream review (§5) from the previous
   `<W>/before.md` if there is one.
4. Open pull requests: `gh pr list --state open`. Dependabot PRs are handled in the matching section (merge as
   is when CI is green; if your PR supersedes one, comment "included in #<yours>" and close it). Do not touch PRs
   opened by people.

## 2. Security first (`fix/security-<D>`)

1. Known vulnerabilities in the locked dependencies:
   ```bash
   uv export --frozen --no-hashes --no-emit-project --all-groups --format requirements-txt > .maintenance/req.txt
   uvx pip-audit -r .maintenance/req.txt
   ```
   If pip-audit stops with `PermissionError: <home>, writable by another user`, give it a private cache:
   `mkdir -p -m 700 .maintenance/xdg && XDG_CACHE_HOME=.maintenance/xdg XDG_DATA_HOME=.maintenance/xdg XDG_CONFIG_HOME=.maintenance/xdg uvx pip-audit -r .maintenance/req.txt`
   (and mention the home directory's permissions in the report).
2. The companion mod (`companion/`) has no dependencies (`companion/package.json` lists none). If one was added,
   audit it too (`npm audit` in `companion/`) and question whether the mod needs it at all.
3. GitHub's view: `gh api repos/{owner}/{repo}/dependabot/alerts --jq '.[] | select(.state=="open") | [.security_advisory.severity, .dependency.package.name, .security_advisory.summary] | @tsv'`
   (if the API refuses, note it in the report).
4. Upgrade every package with a fix (`uv lock --upgrade-package <name>`), raise the lower bound in
   `pyproject.toml` when the fixed version needs it, run §4's checks, and merge this PR before anything else.
   A vulnerability without a fix: write it down for the report with what it affects (runtime code shipped in the
   binaries, or only development tools).

## 3. Dev Container and CI (`ci/maintenance-<D>`)

1. **Dev Container features**: update `.devcontainer/devcontainer-lock.json` (use the Dependabot devcontainers PR
   if there is one, else `devcontainer upgrade --workspace-folder .`). A new feature major: read its release
   notes and update `devcontainer.json`. A newer Ubuntu LTS tag of `mcr.microsoft.com/devcontainers/base` is a
   candidate too.
2. **GitHub Actions** are pinned to commit SHAs with the version in a comment (`tests/test_workflows.py` checks
   both). For each `uses:`, find the latest release (`gh api repos/<owner>/<action>/releases/latest --jq .tag_name`),
   resolve its commit (follow an annotated tag: `gh api repos/<o>/<a>/git/refs/tags/<tag>`, then `git/tags/<sha>`
   if the object is a tag), and update the SHA and the comment. Read the release notes for renamed inputs. Run
   `uvx --from actionlint-py actionlint .github/workflows/*.yml`.
3. **Node.js in CI**: `test.yml` pins the major that runs the companion mod's tests (`node-version`, an LTS line;
   the Dev Container's `lts` follows the newest LTS by itself). Move it to a newer LTS line before the pinned one
   reaches its end of life (<https://nodejs.org/en/about/previous-releases>), and run `node --test "companion/test/*.test.mjs"`
   on it.
4. **Claude Code in CI**: `test.yml` pins `CLAUDE_CODE_VERSION`, the Claude Code that runs `claude plugin validate`
   on the companion mod and the marketplace. Move it to the newest version published at least a day ago
   (`npm view @anthropic-ai/claude-code time --json`), run the same two commands in a temporary `HOME` and
   `CLAUDE_CONFIG_DIR`, and fix what the newer check reports (in the mod, with `node --test` passing) in the same PR.
5. **Merging**: no CI builds the Dev Container, and a container cannot rebuild itself.
   - Lockfile-only changes, feature minor/patch updates, Actions, Node.js and Claude Code pin updates: merge when CI
     is green (CI runs the whole build matrix and `claude plugin validate`, so the Actions and the pin are exercised).
   - A base image or feature major goes in its own PR, merged only when `devcontainer build --workspace-folder
     <that branch's checkout>` passes on the host. If this session is inside the container, leave the PR open
     and list "rebuild the container to check, then merge" under follow-ups.

## 4. Python dependencies (`chore/deps-python-<D>`)

1. `uv lock --upgrade`, then `uv sync --frozen`. Raise the lower bounds in `pyproject.toml` to the versions you
   tested when a feature of the new version is used.
2. Majors deserve care:
   - **Pillow**: drawing or the built-in font may change, and so may the libraries its wheels bundle (their licences
     come from Pillow's wheel licence file; `scripts/licenses.py` fails if a bundled library has no text). Run
     `scripts/make_images.py` and `scripts/screenshots.py`; if PNGs change, look at them (before/after) and commit
     the new ones in this PR.
   - **PyInstaller**: read the changelog for macOS (onefile, console), hidden-import and binary collection changes.
     Build the command line here (`uv run pyinstaller --noconfirm cli.spec`), then `scripts/cli_smoke.py` and
     `scripts/licenses.py --platform linux-x86_64 --build build/cli --out <W>/licences.txt`.
   - **websocket-client**: the MiraBox Stream Dock runtime (`adapters/streamdock/runtime`) and the e2e test.
3. **Python patch version**: `.python-version` pins it (3.12.16), so local builds and every CI leg use the same
   uv-managed interpreter. Move it to the newest 3.12.x uv offers (`uv python list 3.12`), then run the Linux
   build and `scripts/licenses.py` locally before merging (a new layout of the interpreter's files shows there), and
   refresh `tests/data/python-files-linux-cpython-<version>.txt` from `build/cli/PKG-00.toc` (the Windows and macOS
   lists from CI's build artifacts, `gh run download`).
4. **Python itself**: when a newer stable Python has been out for three months and Pillow, websocket-client and
   PyInstaller support it, update `.python-version`, `requires-python`, ruff's `target-version`, the
   AGENTS.md/README mentions and the CI badge text in one PR.
5. Checks (fix until they all pass; fixing broken code belongs in this PR):
   ```bash
   uv run ruff check . && uv run ruff format --check .
   uv run pytest --cov                       # fails under the threshold in pyproject.toml
   node --test "companion/test/*.test.mjs"
   uv run python scripts/make_images.py && uv run python scripts/screenshots.py && git status --short
   uv run python cli.py --simulator normal status
   ```
   The Windows/macOS/Linux builds are checked by CI (`build.yml`); wait for all of them to be green.

## 5. Upstream sources (report, do not adopt blindly)

Since the last review (§1), read:

1. **Claude Code's status line** ([documentation](https://code.claude.com/docs/en/statusline)): the fields the
   status line input carries. `src/claude_monitor/domain/formats.py` lists the ones the plugin reads
   (`session_id`, `model`, `cost.total_cost_usd`, `context_window.used_percentage`, `rate_limits.*`). A renamed or
   removed field breaks the readings: fix it in a PR with tests (synthetic JSON only). A new field worth showing:
   describe it in the report.
2. **The mods API** ([types](https://github.com/anthropics/claude-code/blob/main/mods/types/claude-code.d.ts)):
   `gh api "repos/anthropics/claude-code/commits?path=mods/types/claude-code.d.ts&since=<date>"`. Check the events
   and calls the companion mod uses (`companion/hooks/register.js`: `session.start`, `session.measure`,
   `session.state`, `session.end`, `$.session`, `$.fs`, `$.env`, `$.clock`, `$.ui.log`). A change that breaks the mod: fix it in a PR with
   `node --test "companion/test/*.test.mjs"` updated (the fake `$` answers as the types describe); the mod's version moves with
   the project's (§8).
3. **Anthropic's terms** ([legal and compliance](https://code.claude.com/docs/en/legal-and-compliance)): re-read
   what it says about credentials, usage limits and third-party tools. The plugin must keep reading only what Claude
   Code hands to a status line command or a mod. If anything now restricts what the plugin or the mod does, stop
   and **ask** before changing or releasing anything; quote the passage in the report.
4. **MiraboxSpace/StreamDock-Plugin-SDK**: commits to `SDPythonSDK/` since the commit named in
   `THIRD_PARTY_NOTICES.md`. Fixes relevant to `adapters/streamdock/runtime` may be ported in a PR (update the
   commit in THIRD_PARTY_NOTICES.md); manifest format changes (new keys, `Software.MinimumVersion`) are noted.

## 6. Final checks

1. On `main` with everything merged: `git pull --ff-only && uv sync --frozen`, then §4's checks.
2. Independent review: give the merged diffs to a `general-purpose` subagent without your conclusions and fix
   what it finds that is real (in a new PR).
3. Run §2's `pip-audit` again; anything high/critical left goes in the report.

## 7. Real-data check (ask)

Only if a user is at the machine where Claude Code runs: **ask** "Run a read-only check of the real inbox
(`claude-monitor status`)?". It reads the inbox folder only (no clean-up); it changes nothing and sends nothing.
It reads the inbox the bridges here write to, so from WSL that is the Windows plugin's inbox (`claude-monitor inbox`
prints it): `uv run python cli.py status`. Never run `bridge install` or
`bridge uninstall` against the real Claude Code configuration without the user agreeing to that exact change (the
command shows it and keeps a backup); never copy into MiraBox Stream Dock's plugins folder or restart it unless the
user asks.

## 8. Release (ask)

If the merged changes reach users (a security fix, an update of a dependency shipped in the binaries: Pillow,
websocket-client, PyInstaller; or a fix to the companion mod), **ask** "Publish v<next patch> with these updates?".
If yes, follow [the release skill](../release/SKILL.md) (`/release`) with the patch version already chosen: the
version bump PR, the tag, the release workflow, and the checks of the published files. Put its report line in §9.

## 9. Report

End with this (when called by bulk-maintenance, put its summary first):

```markdown
## maintenance <D>
- Security: fixed <packages / none>; left <package, severity, why / none>
- Merged PRs: #<n> <title> …
- Left open: #<n> <title> — <reason>
- Versions: Python <a> → <b> · uv · Pillow · PyInstaller · websocket-client (majors only) · Node.js in CI · Claude Code (validate pin) · Actions
- Upstream: status line docs <changes / none> · mods API types <commits / none> · legal page <changes / none> · StreamDock SDK <commits / none>
- Behaviour changes: <pictures, readings, build output / none>
- Release: <v<x.y.z> published / not released (why)>
- Gates:
  | Check | Result |
  | --- | --- |
  | ruff · pytest --cov · node --test | PASS / FAIL |
  | images unchanged (or reviewed) | … |
  | CI build matrix (Windows, macOS, Linux) | … |
  | devcontainer build (base image / feature major only) | … / SKIP |
  | real-data check (read only) | … / SKIP |
- Follow-ups for the user: <rebuild the container · macOS test (docs/testing-macos.md) · …>
```

## 10. Clean up

- Remove worktrees under `.maintenance/wt/` (`git worktree remove`), and delete merged local branches
  (`git branch -d`).
- Keep `.maintenance/` (the next run compares against `before.md` and the logs). It is git-ignored.
