// Claude Monitor (Unofficial) bridge: a Claude Code mod for the Claude Monitor MiraBox Stream Dock plugin.
// Not affiliated with or endorsed by Anthropic.
//
// It writes one small JSON record per session to <inbox>/mod/<session id>.json, where the Stream Dock plugin
// reads it (format 1, described in docs/service.md of the repository):
//   - the plan's rate-limit windows, the session's cost and context, from the `session.measure` event (the same
//     figures as Claude Code's status line and $.session.usage()), with the time they were measured;
//   - what the session is doing (busy, waiting for you, idle), from the `session.state` event;
//   - that the session ended, from `session.end`.
// A /clear or a resume goes on under a new session id without a new `session.start`: the mod notices the new id at
// the next event and starts a fresh record for it. Every hook passes its event on, whatever happens here.
// It never reads prompts, messages, tool calls or project files, and it makes no network request. The inbox comes
// from the plugin's `inbox` option, else CLAUDE_MONITOR_INBOX, else the bridge.json that `claude-monitor bridge
// install` wrote into the Claude Code configuration folder, else %LOCALAPPDATA% on Windows. Only an absolute path is
// used (Claude Code would put a relative one inside the session's project); without one the mod does nothing.

export const FORMAT = 1
const ID = /^[A-Za-z0-9_.-]{1,100}$/
const KIND = /^[a-z0-9_]{1,40}$/

function clean(text, limit) {
  return String(text).replace(/[^A-Za-z0-9_.-]/g, "_").slice(0, limit)
}

function join(...parts) {
  return parts.map((p, i) => (i === 0 ? String(p).replace(/[\\/]+$/, "") : String(p).replace(/^[\\/]+|[\\/]+$/g, ""))).join("/")
}

/** Where the session runs, like the status line bridge names it: wsl-<distribution>, windows, darwin or linux. */
export function environmentName(env) {
  if (env.WSL_DISTRO_NAME) return clean(`wsl-${env.WSL_DISTRO_NAME}`, 40)
  if (env.OS === "Windows_NT") return "windows"
  if (typeof env.HOME === "string" && env.HOME.startsWith("/Users/")) return "darwin"
  return "linux"
}

function finite(value) {
  return typeof value === "number" && Number.isFinite(value) ? value : null
}

/** The record the plugin reads (format 1). `measure` is a `session.measure` event or $.session.usage()'s answer. */
export function buildRecord({ sessionId, environment, surface, model, measure, measuredAt, state, since, ended, now }) {
  const windows = Array.isArray(measure?.rateLimits) ? measure.rateLimits : []
  return {
    format: FORMAT,
    source: "mod",
    session_id: sessionId,
    environment,
    surface: typeof surface === "string" ? surface : null,
    captured_at: now,
    measured_at: measure && finite(measuredAt) !== null ? measuredAt : null,
    model: typeof model === "string" ? model : null,
    rate_limits: windows
      .filter((w) => w && typeof w.kind === "string" && KIND.test(w.kind) && finite(w.percentUsed) !== null)
      .map((w) => {
        const resets = typeof w.resetsAt === "string" ? Date.parse(w.resetsAt) : NaN
        return { kind: w.kind, percent: w.percentUsed, resets_at: Number.isFinite(resets) ? resets / 1000 : null }
      }),
    cost_usd: finite(measure?.cost?.usd),
    context_percent: finite(measure?.context?.percent),
    state: state ? { status: state.status, waiting_for: state.waitingFor ?? null, since: since ?? null } : null,
    ended: Boolean(ended),
  }
}

/**
 * Whether `path` is a local absolute path where this session runs. Claude Code resolves a relative path under the
 * session's working folder, which would put `inbox/mod/...` into every project, and its file calls refuse network
 * locations. Linux, macOS and WSL: `/...` (a Windows path such as `C:\\...` is not a path in WSL). Windows: `X:\\...` or
 * `X:/...`; a path that starts with `\\\\` or `//` (a share, `\\\\?\\`, `\\\\.\\`) is not used.
 */
export function isAbsolute(path, env) {
  if (typeof path !== "string" || !path) return false
  if (env.OS === "Windows_NT" && !env.WSL_DISTRO_NAME) {
    return /^[A-Za-z]:[\\/]/.test(path)
  }
  return path.startsWith("/")
}

/**
 * The inbox folder, or null when none is known (see the header). A place that is set but not absolute is skipped,
 * and `report` says so.
 */
export async function resolveInbox($, options, report = () => {}) {
  const env = {
    WSL_DISTRO_NAME: await $.env.get("WSL_DISTRO_NAME"),
    OS: await $.env.get("OS"),
  }
  const usable = (path, where) => {
    if (isAbsolute(path, env)) return true
    report(
      `streamdock-usage-bridge: the inbox ${where} (${path}) is not a local absolute path here, so it is not used. ` +
        "Paste the folder `claude-monitor mod` prints on this machine.",
    )
    return false
  }
  const given = typeof options?.inbox === "string" ? options.inbox.trim() : ""
  if (given && usable(given, "option")) return given
  const fromEnv = await $.env.get("CLAUDE_MONITOR_INBOX")
  if (fromEnv && usable(fromEnv, "in CLAUDE_MONITOR_INBOX")) return fromEnv
  const home = (await $.env.get("HOME")) || (await $.env.get("USERPROFILE"))
  const configDir = (await $.env.get("CLAUDE_CONFIG_DIR")) || (home ? join(home, ".claude") : null)
  if (configDir && isAbsolute(configDir, env)) {
    try {
      const state = JSON.parse(await $.fs.read(join(configDir, "claude-monitor", "bridge.json")))
      if (state && typeof state.inbox === "string" && state.inbox && usable(state.inbox, "in bridge.json")) {
        return state.inbox
      }
    } catch {
      // no bridge installed, or an unreadable file: try the next place
    }
  }
  const local = await $.env.get("LOCALAPPDATA")
  const fallback = local ? join(local, "ClaudeMonitorStreamDock", "inbox") : null
  return fallback && isAbsolute(fallback, env) ? fallback : null
}

async function environment($) {
  return environmentName({
    WSL_DISTRO_NAME: await $.env.get("WSL_DISTRO_NAME"),
    OS: await $.env.get("OS"),
    HOME: await $.env.get("HOME"),
  })
}

async function surfaceOf($) {
  try {
    const all = await $.session.surfaces()
    if (Array.isArray(all)) return typeof all[0] === "string" ? all[0] : null
  } catch {
    // a version without it: ask the older way
  }
  try {
    return await $.session.surface()
  } catch {
    return null
  }
}

// Claude Code reads this file before it runs it: every hook must be a function literal at its `on(...)`, and `$` may
// only be handed to functions declared at the top of the file. So the helpers live here and take the state `s` of
// one register() call, instead of being closures inside it.

function newState(options) {
  const s = { options, id: null, inbox: undefined, environment: null, surface: null, model: null }
  Object.assign(s, { measure: null, measuredAt: null, state: { status: "idle" }, since: null, ended: false })
  return Object.assign(s, { queue: Promise.resolve(), reported: new Set() })
}

// Looks for the inbox; a problem is a line in the transcript (not sent to the model), once per message.
async function lookForInbox($, s) {
  s.inbox = await resolveInbox($, s.options, (text) => {
    if (s.reported.has(text)) return
    s.reported.add(text)
    try {
      $.ui.log(text)
    } catch {
      // a surface that cannot show it: nothing else to do
    }
  })
}

async function findInbox($, s) {
  if (s.inbox === undefined) {
    await lookForInbox($, s)
    s.environment = await environment($)
  }
}

// The session this process works for now; a new id (after /clear or a resume) starts a fresh record.
async function bind($, s) {
  const id = await $.session.id()
  const valid = typeof id === "string" && ID.test(id) ? id : null
  if (valid !== s.id) {
    Object.assign(s, { id: valid, measure: null, measuredAt: null, ended: false, state: { status: "idle" } })
    s.since = await $.clock.now()
    s.surface = await surfaceOf($)
  }
  await findInbox($, s)
  return s.inbox && s.id
}

async function writeNow($, s) {
  if (!s.inbox || !s.id) return
  const record = buildRecord({
    sessionId: s.id,
    environment: s.environment,
    surface: s.surface,
    model: s.model,
    measure: s.measure,
    measuredAt: s.measuredAt,
    state: s.state,
    since: s.since,
    ended: s.ended,
    now: await $.clock.now(),
  })
  await $.fs.write(join(s.inbox, "mod", `${s.id}.json`), JSON.stringify(record))
}

// One write at a time, each with the latest figures.
function write($, s) {
  s.queue = s.queue.then(() => writeNow($, s)).catch(() => {})
  return s.queue
}

// Runs `update` for a session event and writes; a failure here never keeps the event from going on.
async function observe($, s, update) {
  try {
    if (await bind($, s)) {
      await update()
      await write($, s)
    }
  } catch {
    // nothing of this mod may disturb the session
  }
}

export function register(on, options = {}) {
  const s = newState(options)

  on("session.start", async ($, e, next) => {
    await observe($, s, async () => {
      await lookForInbox($, s) // a new process: look for the inbox again
      s.model = await $.session.model()
    })
    return next(e)
  })

  on("session.measure", async ($, e, next) => {
    await observe($, s, async () => {
      s.measure = { rateLimits: e.rateLimits, cost: e.cost, context: e.context }
      s.measuredAt = await $.clock.now()
      s.model = await $.session.model()
    })
    return next(e)
  })

  on("session.state", async ($, e, next) => {
    await observe($, s, async () => {
      if (e.status !== s.state.status) s.since = await $.clock.now()
      s.state = { status: e.status, waitingFor: e.waitingFor }
    })
    return next(e)
  })

  // The ending session by the id the event names: inside this hook $.session.id() may already answer the next one.
  on("session.end", async ($, e, next) => {
    try {
      const id = typeof e?.sessionId === "string" && ID.test(e.sessionId) ? e.sessionId : null
      await findInbox($, s)
      if (id && s.inbox && id === s.id) {
        s.ended = true
        await write($, s)
      } else if (id && s.inbox) {
        const record = buildRecord({ sessionId: id, environment: s.environment, ended: true, now: await $.clock.now() })
        await $.fs.write(join(s.inbox, "mod", `${id}.json`), JSON.stringify(record))
      }
    } catch {
      // nothing of this mod may disturb the session
    }
    return next(e)
  })
}
