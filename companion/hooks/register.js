// Claude Monitor (Unofficial) bridge: a Claude Code mod for the Claude Monitor MiraBox Stream Dock plugin.
// Not affiliated with or endorsed by Anthropic.
//
// It writes one small JSON record per session to <inbox>/mod/<session id>.json, where the Stream Dock plugin
// reads it (format 1, described in docs/service.md of the repository):
//   - the plan's rate-limit windows, the session's cost and context, from the `session.measure` event (the same
//     figures as Claude Code's status line and $.session.usage());
//   - what the session is doing (busy, waiting for you, idle), from the `session.state` event;
//   - that the session ended, from `session.end`.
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
export function buildRecord({ sessionId, environment, surface, model, measure, state, since, ended, now }) {
  const windows = Array.isArray(measure?.rateLimits) ? measure.rateLimits : []
  return {
    format: FORMAT,
    source: "mod",
    session_id: sessionId,
    environment,
    surface: typeof surface === "string" ? surface : null,
    captured_at: now,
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

export function register(on, options = {}) {
  const s = { id: null, inbox: undefined, environment: null, surface: null, model: null, measure: null }
  s.state = { status: "idle" }
  s.since = null
  s.ended = false
  let queue = Promise.resolve()

  async function prepare($) {
    if (s.inbox === undefined) {
      s.inbox = await resolveInbox($, options)
      s.environment = await environment($)
    }
    if (s.id === null) {
      const id = await $.session.id()
      s.id = typeof id === "string" && ID.test(id) ? id : null
      s.surface = await $.session.surface()
    }
    return s.inbox && s.id
  }

  async function writeNow($) {
    if (!(await prepare($))) return
    const record = buildRecord({
      sessionId: s.id,
      environment: s.environment,
      surface: s.surface,
      model: s.model,
      measure: s.measure,
      state: s.state,
      since: s.since,
      ended: s.ended,
      now: await $.clock.now(),
    })
    await $.fs.write(join(s.inbox, "mod", `${s.id}.json`), JSON.stringify(record))
  }

  // One write at a time, each with the latest figures; a failed write never disturbs the session.
  function write($) {
    queue = queue.then(() => writeNow($)).catch(() => {})
    return queue
  }

  on("session.start", async ($, e, next) => {
    // a new session (also after /clear or a resume): find its id and the inbox again
    Object.assign(s, { id: null, inbox: undefined, measure: null, ended: false, state: { status: "idle" } })
    s.since = await $.clock.now()
    s.model = await $.session.model()
    await write($)
    return next(e)
  })

  on("session.measure", async ($, e, next) => {
    s.measure = { rateLimits: e.rateLimits, cost: e.cost, context: e.context }
    s.model = await $.session.model()
    await write($)
    return next(e)
  })

  on("session.state", async ($, e, next) => {
    if (e.status !== s.state.status) s.since = await $.clock.now()
    s.state = { status: e.status, waitingFor: e.waitingFor }
    await write($)
    return next(e)
  })

  on("session.end", async ($, e, next) => {
    s.ended = true
    await write($)
    s.id = null
    return next(e)
  })
}
