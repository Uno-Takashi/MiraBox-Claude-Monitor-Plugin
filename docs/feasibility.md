# Feasibility

Checked on 2026-12-22 for the Claude Monitor plugin for MiraBox Stream Dock, an unofficial plugin that is not
affiliated with or endorsed by Anthropic. Verdict: **Go with limits**, approved by the user on 2026-12-22 (see
[Decisions](#decisions)).

## Summary

- **Interface**: no single official API reports Claude plan usage to a third-party program. Claude Code itself
  hands the same figures to user-configured extensions, all documented:
  - the status line's input JSON (`rate_limits.five_hour` / `seven_day`, cost, context, model);
  - the mods API (`$.session.usage()` and the `session.measure` event: rate-limit windows, cost, context);
  - hooks (session activity, permission prompts, limit errors);
  - the `/usage` report as a structured `usage_report` (Agent SDK type, marked experimental);
  - OpenTelemetry (tokens and cost, no plan limits);
  - `claude agents --json` (running sessions and whether they wait for you).

  Local transcripts and the session registry are undocumented. API organizations have the official Usage & Cost
  Admin API.
- **Authentication**: the recommended sources need no credentials. The user's Claude Code writes the data
  locally, or the plugin runs the user's own `claude` binary, which signs itself in.
  - The plugin never reads OAuth tokens, keychains or cookies.
  - Only the optional Admin API source needs a key (an organization admin key).
- **Limits**:
  - Plan figures exist only for Pro, Max and Ultra subscribers.
  - They exist only after a Claude Code session has received a response. The `/usage` route has no such limit,
    but its endpoint is rate limited.
  - There are no per-model weekly windows except through `/usage`.
  - Admin API tokens arrive about 30 minutes late; cost is daily.
- **Operating systems**: Windows (with Claude Code on Windows and in WSL) was checked on the developer's PC.
  macOS is expected to work the same way (`~/.claude`), but is not tested here.
- **Stream Dock**: N4 Pro keys are 144x144 and one knob segment is 176x112 (verified with Stream Dock 3.10.206 by
  the sibling plugins, `references/hardware-notes.md` of the skill).
- **Not possible / limits**:
  - The Claude desktop app's chat, claude.ai and the mobile apps expose no usage data. Their use counts toward
    the same plan limits, which Claude Code reports.
  - The status line does not run in the VS Code panel, so VS Code needs the companion mod, `/usage` or local
    files.
  - Claude Code in WSL cannot reach a server on the Windows host at `127.0.0.1` in WSL's default NAT networking,
    so every bridge writes files instead.

## How the sources relate

- **Plan limits are account-wide.** The 5-hour session window and the weekly window are shared by claude.ai, the
  desktop apps and Claude Code: "your usage of all different Claude product surfaces" counts "towards the same
  usage limit" (https://support.claude.com/en/articles/11647753, checked 2026-12-22). One reading from any Claude Code session on any machine therefore covers the chat apps too. It ages
  until the next reading, and the plugin drops a window once its reset time has passed, as Claude Code does.
- **Tokens and cost are per client.** Only Claude Code leaves local records (transcripts, status line cost,
  OpenTelemetry). The desktop chat, claude.ai and mobile leave none.
- **API usage is separate.** Usage billed to an API key (Claude Console) is reported only by the Admin API, and
  only to organization admins.

## Sources

| # | Source | Official? | Where | Credentials | Clients covered | Stability | Verified here |
|---|---|---|---|---|---|---|---|
| S1 | Status line input JSON, forwarded by a small bridge command | Official, documented | `statusLine` command in Claude Code settings; JSON on stdin | none | `claude` in a terminal: Windows, WSL/Linux, macOS; JetBrains terminal (inferred). **Not** the VS Code panel (issue #107376, community tests on 2.1.351). Desktop Code tab: unknown | Documented fields; `rate_limits` only for Pro/Max/Ultra and after the first response | n (docs only) |
| S2 | Companion Claude Code mod (a Claude Code plugin) writing `$.session.usage()` / `session.measure` figures to a file | Official, documented (mods are on by default since 2.1.287; new API) | `~/.claude/plugins`; writes with `$.fs.write` | none | Terminal, VS Code panel (extension 2.1.299+), Desktop Code tab. **Not** Desktop WSL or SSH sessions ("plugins aren't available in WSL sessions"); but Claude Code in WSL loads a mod installed in WSL's own `~/.claude`, also with the Desktop WSL-session environment (2026-12-24, below) | Public type declarations; may evolve | n (docs and type declarations only) |
| S3 | `/usage` through the user's own `claude` binary (`claude -p "/usage" --output-format stream-json`, read `usage_report`) | Official interface; `SDKUsageReport` is documented as experimental. Its delivery through the CLI's stream-json is inferred | the plugin starts `claude` (Windows, or in WSL with `wsl.exe`, or macOS) | The user's Claude Code login, used by Claude Code itself; the plugin never sees it. **Needs consent** | Any account with a claude.ai sign-in; covers use on every surface | Experimental type; the usage endpoint is rate limited ("Showing last-known usage") | n (needs consent) |
| S4 | Hooks (command hooks writing a file; HTTP hooks for Windows-native sessions) | Official, documented | `hooks` in Claude Code settings | none | "Hooks run in the terminal, IDE extensions, the Desktop app, and cloud sessions"; Desktop WSL sessions: a command hook in WSL's user settings runs there (observed 2026-12-24) | Documented | n |
| S5 | `claude agents --json` (running sessions: `status` busy / waiting / idle, `waitingFor`) | Official, documented | the plugin runs `claude` | none (runs the binary) | Wherever `claude` is on the path. Whether VS Code and Desktop sessions are listed: unknown | Documented | n |
| S6 | Session registry `~/.claude/sessions/<pid>.json` | Undocumented | local files | none | All local surfaces (observed entry points `claude-vscode`, `claude-desktop`) | Internal, may change | y (field names, value counts) |
| S7 | Transcripts `~/.claude/projects/<project>/<session>.jsonl` | Location documented; format "internal to Claude Code and changes between versions" | local files; they hold conversations, so only usage fields may be parsed | none | All local surfaces | "can break on any release" | y (structure only) |
| S8 | OpenTelemetry export to a receiver in the plugin | Official, documented | `CLAUDE_CODE_ENABLE_TELEMETRY=1` and `OTEL_*` variables | none | Every surface that reads the settings `env` (inferred). WSL in NAT mode would need the host IP and a firewall rule | Documented; "Cost metrics are approximations" | n |
| S9 | Usage & Cost Admin API, Claude Code Analytics API | Official, documented | `api.anthropic.com/v1/organizations/...` | Admin API key (`sk-ant-admin01-...`): organization admin only; manages the whole organization; no read-only scope | Claude Console organizations only. Not individual accounts, not Team plans, not Pro/Max limits | Stable. Tokens about 30 min late (legacy report); cost daily; new analytics 4 to 24 h | n |
| S10 | Undocumented OAuth usage endpoint (`api.anthropic.com/api/oauth/usage`) | Undocumented | needs Claude Code's OAuth token (`.credentials.json` or the macOS Keychain) | The user's OAuth token | n/a | Changed shape once; persistent 429s reported (issue #30930) | n: **rejected** (terms) |
| S11 | claude.ai web endpoints with the `sessionKey` cookie | Undocumented | browser cookie store | Browser session cookie | n/a | Cloudflare challenges | n: **rejected** (terms) |
| S12 | Claude desktop app local data | No usage data documented | `%APPDATA%\Claude` or the MSIX package folder `Claude_pzs8sxrjxfjjc`; `~/Library/Application Support/Claude` | n/a | n/a | n/a | Package folder exists; nothing read |

## Data by source

"Hits only" means the record appears when a limit is reached, with no percentage.

| Data | S1 status line | S2 mod | S3 `/usage` | S4 hooks | S5/S6 sessions | S7 transcripts | S8 OTel | S9 Admin API |
|---|---|---|---|---|---|---|---|---|
| 5-hour window: % used, reset | yes (`rate_limits.five_hour.used_percentage`, `resets_at` epoch s) | yes (`rateLimits[]` kind `five_hour`, `percentUsed`, `resetsAt` ISO) | yes (`limits[]` kind `session`, `percent`, `resets_at`) | no | no | hits only (`quotaLimits`: `rateLimitType`, `status`, `resetsAt`; observed) | no | no |
| Weekly window: % used, reset | yes (`seven_day`) | yes (`seven_day`) | yes (`weekly_all`) | no | no | hits only | no | no |
| Per-model or per-surface weekly windows | no | no | yes (`weekly_scoped` with `scope.model` / `scope.surface`) | no | no | no | no | no |
| Usage credits spent / cap | no (`spend_limit` only behind a gateway) | gateway `spend_limit` only | yes (`extra_usage`) | no | no | no | no | API spend only |
| Limit reached | 100 % | 100 % | `severity` | `StopFailure` matcher `rate_limit`; `Notification` `quota_auto_resume_*` | no | `quotaLimits.status` `rejected` | `api_error` events | no |
| Tokens | session totals (`context_window.total_*`) | per request (`turn.step` result usage) | the run's own session only | no | no | per message (`message.usage.*`) | `claude_code.token.usage` by type and model | per time bucket |
| Cost (estimate) | session `cost.total_cost_usd` (list price) | session `cost` | the run's own session only | no | no | computed from a price table; `cost-state` totals (observed) | `claude_code.cost.usage` | billed cost (API) |
| Model | `model.display_name` | yes | n/a | `model` | n/a | `message.model` | `model` attribute | `group_by=model` |
| Context window % | `context_window.used_percentage` | `context` | n/a | window size only | n/a | derivable | n/a | n/a |
| Running sessions; busy / waiting / idle | per-session snapshots | per session | n/a | from events (`SessionStart`, `UserPromptSubmit`, `Stop`, `SessionEnd`) | yes (`status`; S5 also `waitingFor`) | n/a | `session.count` | n/a |
| Needs you (permission or input) | no | inferred from events | no | `Notification` `permission_prompt`, `idle_prompt`, `agent_needs_input` | `waiting` | n/a | n/a | n/a |

## Clients

| Client | What the plugin can get | How |
|---|---|---|
| Claude Code CLI on Windows | S1 to S8 | `%USERPROFILE%\.claude`; HTTP to `127.0.0.1` works too |
| Claude Code CLI in WSL | S1 to S8 | The bridge writes into a Windows folder (`/mnt/c/...`), or the plugin reads `\\wsl.localhost\<distro>\home\<user>\...`. HTTP to the Windows host needs its IP in NAT mode (Microsoft documentation) |
| VS Code extension (Windows or WSL remote) | S2, S3, S4, S6, S7, S8 (inferred) | The status line does not run there (issue #107376) |
| Claude desktop app, Code tab | S2 (in WSL sessions only when installed inside WSL; not SSH), S3, S4, S6, S7 (transcripts in `~/.claude/projects`, documented; `claude-desktop` sessions observed in WSL) | Status line: unknown locally; WSL sessions ran none (2026-12-24) |
| Claude desktop app chat, claude.ai, mobile | Plan limits only, through any Claude Code reading (S1 to S3) | No local or documented usage data |
| macOS (CLI and desktop app) | Same as Windows | `~/.claude`; tokens live in the Keychain and are never touched. Not tested here |
| Anthropic API (Console organization) | S9 with an Admin API key | Opt-in |

## Findings

| Question | Answer | Source | Checked |
|---|---|---|---|
| Interface exists and is documented | Status line `rate_limits`: "appears only for claude.ai Pro, Max, and Ultra subscribers ... only after the first API response in the session ... Claude Code drops a window once its `resets_at` time passes" | https://code.claude.com/docs/en/statusline | 2026-12-22 |
| | Mods: `$.session.usage()` "returns context window use and plan limits"; `session.measure` fires "when a rate-limit window moves a whole point". Where mods run: terminal, Desktop Code tab "except in a WSL or SSH session", VS Code chat panel (2.1.299+), `claude -p` | https://code.claude.com/docs/en/plugins/mods/overview, https://code.claude.com/docs/en/plugins/mods/api, https://github.com/anthropics/claude-code/blob/main/mods/types/claude-code.d.ts | 2026-12-22 |
| | `/usage` structured report: "`usage_report` is a structured copy of the `/usage` report ... The type is experimental: its shape may change". It requires a claude.ai credential with a known plan type or the `user:profile` scope, and no usage-based billing | https://code.claude.com/docs/en/agent-sdk/typescript | 2026-12-22 |
| | Hooks: `Notification` matchers (`permission_prompt`, `idle_prompt`, `agent_needs_input`, `quota_auto_resume_*`), `StopFailure` matchers (`rate_limit`, ...), HTTP hooks ("Connection failure: non-blocking error") | https://code.claude.com/docs/en/hooks | 2026-12-22 |
| | `claude agents --json`: running sessions with `pid`, `status` (`busy`, `waiting`, `idle`), `waitingFor`, `kind`, `cwd` | https://code.claude.com/docs/en/agent-view | 2026-12-22 |
| | OpenTelemetry: `claude_code.token.usage`, `claude_code.cost.usage`, `claude_code.session.count`, `claude_code.active_time.total`; metrics export every 60 s by default; no plan limits | https://code.claude.com/docs/en/monitoring-usage | 2026-12-22 |
| | Transcripts: "The entry format is internal to Claude Code and changes between versions, so scripts that parse these files directly can break on any release"; 30-day retention (`cleanupPeriodDays`) | https://code.claude.com/docs/en/sessions | 2026-12-22 |
| | Admin API: `GET /v1/organizations/usage_report/messages` (tokens, about 30 min late; polling once a minute supported), `GET /v1/organizations/cost_report` (daily), `GET /v1/organizations/analytics/{usage,cost}` (beta, 4 to 24 h), `GET /v1/organizations/usage_report/claude_code` (daily) | https://platform.claude.com/docs/en/manage-claude/usage-cost-api, https://platform.claude.com/docs/en/manage-claude/usage-cost-analytics-api, https://platform.claude.com/docs/en/manage-claude/claude-code-analytics-api | 2026-12-22 |
| Authentication and credentials | S1 to S8 need none from the plugin. S3 relies on Claude Code's own sign-in. S9: an Admin API key that only an organization admin can create; it "cannot call Claude" but manages members, keys and workspaces, and has no scopes to choose | https://platform.claude.com/docs/en/manage-claude/admin-api-keys | 2026-12-22 |
| Terms for credentials | "developers may not collect, store, or intermediate Claude.ai credentials or session tokens"; "Advertised usage limits for Pro, Max, and Ultra plans assume ordinary, individual usage of Claude Code and the Agent SDK"; "Anthropic reserves the right to take measures to enforce these restrictions". Therefore S10 and S11 are rejected | https://code.claude.com/docs/en/legal-and-compliance | 2026-12-22 |
| Trademarks | "You may only use our trademarks as specifically permitted by us"; no use "in a manner that implies Anthropic's sponsorship or endorsement". The Claude Code legal page also says not to use the Claude Code or Anthropic names or logos "as part of your own product ... name" (written for products that embed Claude Code) | https://www.anthropic.com/legal/trademark-guidelines, https://code.claude.com/docs/en/legal-and-compliance | 2026-12-22 |
| Rate limits, push or poll, latency | S1 runs on each new assistant message (debounced 300 ms) and optionally on `refreshInterval`. S2 is pushed by `session.measure`. The plugin polls local files every few seconds while a control is visible. S3 should be polled at most every 10 minutes and on a key press. S9 at most once a minute (docs) | statusline, mods types, usage-cost-api | 2026-12-22 |
| Reach on Windows | The plugin runs as the user. It reads `%USERPROFILE%\.claude`, and WSL files through `\\wsl.localhost` or a bridge folder under `/mnt/c`. In WSL NAT mode, Linux reaches a Windows server only at the host IP (and through the firewall); in mirrored mode `127.0.0.1` works both ways | https://learn.microsoft.com/en-us/windows/wsl/networking | 2026-12-22 |
| Reach on macOS | `~/.claude` (documented). The plugins folder `~/Library/Application Support/HotSpot/StreamDock/plugins/` comes from upstream. The OAuth token in the Keychain is never touched | https://code.claude.com/docs/en/claude-directory, skill `references/hardware-notes.md` | 2026-12-22 |
| Stream Dock controls on the user's device | N4 Pro: keys 144x144, knob segment 176x112, `dialRotate` / `dialUp`; verified by the sibling plugins on Stream Dock 3.10.206, Windows 11. This PC's Stream Dock version is to be confirmed in step 15 | skill `references/hardware-notes.md` | 2026-12-22 |
| Elevation | None. The OTel receiver would need a firewall rule only for WSL in NAT mode (avoided by using files) | inferred | 2026-12-22 |
| Exclusive access | None: reading files does not lock them; Claude Code writes transcripts and registry files concurrently, so reads must tolerate partial last lines | inferred | 2026-12-22 |
| Write risks | Claude Code itself is never written to by the plugin at run time. Setting up the bridge (status line, hooks, mod) changes the user's Claude Code settings: only with consent, with a backup, and never replacing an existing status line (chain to it) | plan | 2026-12-22 |

## Probes on the real service or device

All read-only and local, on the developer's PC: Windows 11 (build 26300), WSL2 Ubuntu. No Anthropic endpoint was
called, and no credentials file was opened. `.credentials.json` exists in both Claude config folders; it was
noted, not read.

| Date | Command (read-only) | Environment | Result |
|---|---|---|---|
| 2026-12-22 | Structure-only Python script over the 60 newest transcripts: key names, entry types, usage key names and types, model ids. It prints no message content | WSL, Claude Code 2.1.353 (newest in the session registry) | Assistant entries carry `message.usage.{input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens, cache_creation, server_tool_use, service_tier, speed, iterations}`, `message.model`, `timestamp` (ISO, ms, Z), `requestId`. `quotaLimits` (`rateLimitType`, `status`, `resetsAt`, overage fields) appears only on limit hits (`five_hour` / `rejected`). `cost-state` entries carry `totalCostUSD` and `modelUsage` |
| 2026-12-22 | Same script, 20 newest transcripts | Windows `%USERPROFILE%\.claude` (`claude.exe` on the path: 2.1.158) | Same usage fields |
| 2026-12-22 | Session registry: field names and counts of `version`, `kind`, `entrypoint`, `status` only | WSL `~/.claude/sessions` | Fields `pid`, `sessionId`, `cwd`, `startedAt`, `version`, `kind`, `entrypoint`, `status`, `updatedAt`, ...; `status` in {`busy`, `waiting`, `idle`, absent}; entry points `claude-vscode` and `claude-desktop`. Files of ended processes stay, so liveness needs `updatedAt` or the process id |
| 2026-12-22 | `wslinfo --networking-mode` | WSL | `nat` |
| 2026-12-22 | Folder names only | Windows | Claude desktop app installed as the MSIX package `Claude_pzs8sxrjxfjjc`; nothing inside was read |

## Verified and unverified

- Verified on this PC: the transcript and session-registry structures above (two Claude Code installations); WSL
  networking mode; where the files live on Windows and in WSL.
- Verified only from documentation: everything about the status line, mods, hooks, `/usage` report,
  `claude agents --json`, OpenTelemetry and the Admin API.
- Not verified:
  - S1, S2, S4 and S5 running on this PC: they need the user's Claude Code session and settings changes, left to
    the user.
  - S3: it uses the user's account through Claude Code.
  - S9: no admin key.
  - The status line in the Desktop Code tab.
  - Hooks in Desktop WSL sessions.
  - Whether `claude agents --json` lists VS Code and Desktop sessions.
  - Whether `/usage` in `-p` mode spends model tokens (inferred: no).
  - macOS as a whole.

### After building 0.1.0 (2026-12-22)

- Verified here: the POSIX bridge (tests on Linux) and the PowerShell bridge with Windows PowerShell on Windows 11
  (raw bytes kept, non-ASCII text intact, the file replaced in place, `-Pass` passes the same bytes on; about 0.25 s
  per run); the installer and the command line on temporary configuration folders, also as frozen binaries on Windows
  and Linux; the plugin as a frozen Windows binary against a fake Stream Dock, on the simulator and on a temporary
  inbox folder; the mod's record read by the plugin's parser (contract test).
- Still not verified, for a session with the user: the status line bridge and the mod in live Claude Code sessions
  (terminal, VS Code extension, desktop app's Code tab, WSL), the plugin on the real N4 Pro, and macOS.

### Installed on the developer's PC (2026-12-24)

With the user's consent, the plugin was installed into MiraBox Stream Dock, and the status line bridge and the mod
into Claude Code's real configuration on Windows and in WSL (each change shown first, with backups). Checks, with no
credentials read and no Anthropic endpoint called:

| Check | Environment | Result |
|---|---|---|
| How the desktop app runs WSL sessions: process arguments and environment variable names (no values but non-secret flags) | WSL, Claude Code 2.1.355 started by the desktop app | stream-json mode, `--setting-sources=user,project,local`, entry point `claude-desktop`, `CLAUDE_SSH_DAEMON_CHILD=1`. Plugins installed in WSL's `~/.claude` are loaded there (their skills are listed), and a command hook in WSL's user settings runs |
| `statusLine` added to WSL's settings while desktop WSL sessions were running | WSL | no status line file in the inbox: those sessions run no status line command |
| Claude Code `-p` with a temporary configuration folder, a dummy API key and `ANTHROPIC_BASE_URL` set to a local stand-in for the Messages API; the mod from `--plugin-dir` | WSL, the desktop app's 2.1.355 build, with `CLAUDE_SSH_DAEMON_CHILD=1` and entry point `claude-desktop`; Windows, 2.1.355 from npm | the mod loaded; `session.measure` fired (cost and context; no rate-limit windows with an API key); the record reached the Windows plugin's inbox: from WSL through the inbox in `bridge.json` (`/mnt/c/...`), on Windows through `%LOCALAPPDATA%` |
| The installed status line commands, fed made-up status line input | WSL (`sh`), Windows (Git Bash, as Claude Code runs it) | `statusline/wsl-<distribution>--<id>.json` and `statusline/windows--<id>.json` in the inbox; `claude-monitor status` combined both |
| Live sessions after installing (new sessions; those already open had not loaded the mod) | the desktop app's WSL sessions (2.1.355) and a Windows session | the mod wrote `mod/<session>.json` with `rate_limits` (five_hour, seven_day; on a Team plan seat), cost, context and state into the Windows inbox; `surface` was null. No status line file. The plugin ran with the usage knob placed on the device |
| Installing the mod with `claude plugin marketplace add` / `install` | Windows `claude.exe` 2.1.158 (older than mods; it only installs the files); WSL, the desktop app's 2.1.355 build | installed; Claude Code adds `enabledPlugins` and `extraKnownMarketplaces` to the user settings |

Dev containers (2026-12-24, temporary folders and throwaway containers only; nothing of the real configuration was
changed, and no credentials were read):

| Check | Environment | Result |
|---|---|---|
| Which of the developer's dev containers mount the WSL `~/.claude` | WSL, 25 repositories with a `.devcontainer` | 18 bind-mount it at `/home/vscode/.claude`; none mounts the inbox. The containers have no `/mnt/c`; the container user's home is `/home/vscode` (uid 1000) |
| Bind mounts from WSL, `alpine` | Docker Desktop 4.95 (engine 29.8), WSL integration | a `/mnt/c/...` folder mounts (also at the same path); a symbolic link as the source is followed; uid 1000 writes through it; a missing source is created empty, owned by root; a link to a missing folder stops the container (`file exists`) |
| The mod with its configuration folder moved to another home folder, as in a container | WSL, Claude Code 2.1.355, temporary HOMEs, a local stand-in for the API | with the marketplace recorded as GitHub (as installed for real), the mod loads from the cache under the new home; `installed_plugins.json` keeps the old path and is not rewritten. A marketplace from a local folder that is gone fails to load (`cache-miss`) |
| A feature's `mounts` with `${localEnv:HOME}` | devcontainer CLI 0.93, `read-configuration` | expanded (a user-level feature could carry the mount) |
| The whole path: `claude-monitor devcontainer link` to a folder on the Windows drive, then Claude Code `-p` in a throwaway container of a VS Code dev container image (the configuration folder mounted at `/home/vscode/.claude`, the link at `/mnt/claude-monitor-inbox`, `CLAUDE_MONITOR_INBOX` set; the stand-in inside the container) | Docker Desktop on WSL, Claude Code 2.1.353 in the container | without the mount no record; with it the mod's record in the folder on the Windows drive, read by `claude-monitor status` |

Still open: the status line in a live terminal session, and the mod in the VS Code extension (also in a rebuilt dev
container).

## Risks and safety rules

- **Never** read OAuth tokens, `.credentials.json`, the macOS Keychain, browser cookies or `.env` files; never
  call `api.anthropic.com/api/oauth/*` or claude.ai endpoints.
- Transcripts contain the user's conversations. The plugin parses only usage fields (`message.usage`,
  `message.model`, `timestamp`, ids for de-duplication), never logs or displays content, and sends nothing over
  the network.
- Undocumented sources (S6, S7) are opt-in, labelled "undocumented" in the settings, and fail soft: an unknown
  format shows `--`, not an error loop.
- The plugin makes no network requests by default. The only outbound call is the optional Admin API (S9) with a
  key the user provides through the environment or `credentials.env`, never through settings.
- S3 starts the user's `claude` at most every 10 minutes while a control shows it, plus on a key press, and never
  sends a prompt other than `/usage`. If the probe shows that it spends tokens or hits the endpoint's rate limit,
  it is dropped.
- Bridge setup edits Claude Code settings only with the user's consent, keeps a backup, and chains to an existing
  status line instead of replacing it.
- **Naming**: the repository and the planned display name contain "Claude", a trademark of Anthropic. The plugin
  says "unofficial, not affiliated with Anthropic" everywhere, uses no Anthropic or Claude logo, and avoids
  Anthropic's colours (no terracotta orange). Whether to keep "Claude" in the display name is the user's call
  (see below).

## Decisions

Made by the user on 2026-12-22, from the options this report listed:

| # | Question | Decision |
|---|---|---|
| 1 | Verdict | **Go with limits** |
| 2 | Plan-usage sources | **(a) the status line bridge and (b) the companion Claude Code mod**, both official. Nothing else is built |
| 3 | Undocumented local files (transcripts, session registry) | **Not used** |
| 4 | Credentials | **None.** No `/usage` runs through the user's `claude` (S3), no Admin API (S9), never OAuth tokens or cookies (S10, S11) |
| 5 | Bridge transport for WSL | **Files in a Windows folder** (the plugin's inbox under `%LOCALAPPDATA%`), written through `/mnt/c`; no networking change |
| 6 | Display name | **"Claude Monitor (Unofficial)"**. Every description says it is unofficial and not affiliated with or endorsed by Anthropic; no Anthropic or Claude logo |
| 7 | Design | Icon family **geometric**, control-bar layout **A "number and bar"**, usage key face **B "number and bar"**, themes **mono** (default) plus **status** and **accent** (see `docs/design.md`) |
| 8 | Dev containers (2026-12-24) | **A bind mount per project**: `claude-monitor devcontainer link` makes `~/.claude/claude-monitor/inbox` a link to the inbox; a project's `devcontainer.json` mounts it at `/mnt/claude-monitor-inbox` and sets `CLAUDE_MONITOR_INBOX` there. The mod is unchanged. This repository's dev container does so too. The status line in a container's terminal is documented, not fixed |

Considered and not built, so a later version can revisit them with the user:

- S3, `/usage` through the user's own `claude`: experimental, and it means starting Claude Code periodically.
- S4, hooks: activity comes from the mod's `session.state` instead. Hooks would cover Desktop WSL sessions, where mods
  do not run.
- S5, `claude agents --json`: needs a `claude` binary on the path of every environment.
- S6 and S7, the session registry and transcripts: undocumented formats, and transcripts hold conversations.
- S8, OpenTelemetry: no plan limits, and it would need networking from WSL.
- S9, the Admin API: needs an organization admin key with full rights.
- S10 and S11, the OAuth usage endpoint and claude.ai cookies: rejected under Anthropic's terms.
- Dev containers, other ways (2026-12-24): the same mount from a published dev container feature in VS Code's
  `dev.containers.defaultFeatures` (no project changes, but every container gets the inbox, a release must publish
  the feature, and a synced setting reaches machines without the link); the plugin also reading an inbox in WSL's
  `~/.claude` over `\\wsl.localhost` (no project changes, but it reverses decision 5, wakes WSL every 2 seconds and
  the mod would have to guess it runs in a container); a fixed container path in the mod (still needs the mount);
  mounting all of `/mnt/c` (the whole Windows drive in every container).

## Open questions

- Does the status line run in the Desktop Code tab's local sessions? (Its WSL sessions ran none; settings hooks do
  run there: 2026-12-24.)
- Which plans get `rate_limits` in a real session? The documentation names Pro, Max and Ultra; a Team plan seat got
  them too (2026-12-24).
- Does `claude agents --json` list sessions started from VS Code and the desktop app?
- Does `claude -p "/usage" --output-format stream-json` carry `usage_report`, and does it spend tokens?
- Several Claude accounts (for example a different sign-in on Windows and in WSL): the status line carries no
  account id. Show readings per environment, or assume one account?
- Do the mods API's file writes reach a Windows folder from a WSL-remote VS Code session (`/mnt/c/...`)? (They do
  from Claude Code in WSL in `-p` mode: 2026-12-24.)
- ~~Dev containers do not see `/mnt/c`: support them (a bind mount of the inbox), or leave them out?~~ Supported
  through a bind mount per project (decision 8, 2026-12-24).
- Dev containers: make the status line command the installer writes portable (the configuration folder and the
  inbox from the environment), so a terminal in a container reports too?
