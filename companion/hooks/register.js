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
// install` wrote into the Claude Code configuration folder, else %LOCALAPPDATA% on Windows; without one it does
// nothing.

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

/** The inbox folder, or null when none is known (see the header). */
export async function resolveInbox($, options) {
  const given = typeof options?.inbox === "string" ? options.inbox.trim() : ""
  if (given) return given
  const fromEnv = await $.env.get("CLAUDE_MONITOR_INBOX")
  if (fromEnv) return fromEnv
  const home = (await $.env.get("HOME")) || (await $.env.get("USERPROFILE"))
  const configDir = (await $.env.get("CLAUDE_CONFIG_DIR")) || (home ? join(home, ".claude") : null)
  if (configDir) {
    try {
      const state = JSON.parse(await $.fs.read(join(configDir, "claude-monitor", "bridge.json")))
      if (state && typeof state.inbox === "string" && state.inbox) return state.inbox
    } catch {
      // no bridge installed, or an unreadable file: try the next place
    }
  }
  const local = await $.env.get("LOCALAPPDATA")
  return local ? join(local, "ClaudeMonitorStreamDock", "inbox") : null
}

async function environment($) {
  return environmentName({
    WSL_DISTRO_NAME: await $.env.get("WSL_DISTRO_NAME"),
    OS: await $.env.get("OS"),
    HOME: await $.env.get("HOME"),
  })
}

async function surfaceOf($) {
  if (typeof $.session.surfaces === "function") {
    const all = await $.session.surfaces()
    return Array.isArray(all) && typeof all[0] === "string" ? all[0] : null
  }
  return typeof $.session.surface === "function" ? $.session.surface() : null
}

export function register(on, options = {}) {
  const s = { id: null, inbox: undefined, environment: null, surface: null, model: null }
  Object.assign(s, { measure: null, measuredAt: null, state: { status: "idle" }, since: null, ended: false })
  let queue = Promise.resolve()

  // The session this process works for now; a new id (after /clear or a resume) starts a fresh record.
  async function bind($) {
    const id = await $.session.id()
    const valid = typeof id === "string" && ID.test(id) ? id : null
    if (valid !== s.id) {
      Object.assign(s, { id: valid, measure: null, measuredAt: null, ended: false, state: { status: "idle" } })
      s.since = await $.clock.now()
      s.surface = await surfaceOf($)
    }
    if (s.inbox === undefined) {
      s.inbox = await resolveInbox($, options)
      s.environment = await environment($)
    }
    return s.inbox && s.id
  }

  async function writeNow($) {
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
  function write($) {
    queue = queue.then(() => writeNow($)).catch(() => {})
    return queue
  }

  // Runs `update` for a session event and writes; a failure here never keeps the event from going on.
  function observe(update) {
    return async ($, e, next) => {
      try {
        if (await bind($)) {
          await update($, e)
          await write($)
        }
      } catch {
        // nothing of this mod may disturb the session
      }
      return next(e)
    }
  }

  on(
    "session.start",
    observe(async ($) => {
      s.inbox = await resolveInbox($, options) // a new process: look for the inbox again
      s.model = await $.session.model()
    }),
  )

  on(
    "session.measure",
    observe(async ($, e) => {
      s.measure = { rateLimits: e.rateLimits, cost: e.cost, context: e.context }
      s.measuredAt = await $.clock.now()
      s.model = await $.session.model()
    }),
  )

  on(
    "session.state",
    observe(async ($, e) => {
      if (e.status !== s.state.status) s.since = await $.clock.now()
      s.state = { status: e.status, waitingFor: e.waitingFor }
    }),
  )

  on(
    "session.end",
    observe(async () => {
      s.ended = true
    }),
  )
}
