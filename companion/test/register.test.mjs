// Tests of the companion mod with a fake Claude Code: node --test "companion/test/*.test.mjs"
// The fake `$` answers like the mods API types describe (claude-code/mods/types/claude-code.d.ts); every value is
// made up, and every file goes to a temporary folder.
import assert from "node:assert/strict"
import { mkdtemp, readFile, rm, writeFile, mkdir } from "node:fs/promises"
import { tmpdir } from "node:os"
import { join } from "node:path"
import { test } from "node:test"

import { buildRecord, environmentName, register, resolveInbox } from "../hooks/register.js"

function fake({ env = {}, id = "sess-1", model = "Opus", surface = "terminal", now = 1_800_000_000_000, failWrites = false } = {}) {
  const clock = { t: now }
  const $ = {
    env: { get: async (name) => env[name] },
    fs: {
      read: async (path) => readFile(path, "utf8"),
      write: async (path, text) => {
        if (failWrites) throw new Error("disk full")
        await mkdir(join(path, ".."), { recursive: true })
        await writeFile(path, text)
      },
    },
    clock: { now: async () => clock.t },
    session: { id: async () => id, model: async () => model, surface: async () => surface },
  }
  return { $, clock }
}

function load(options) {
  const hooks = {}
  register((name, handler) => (hooks[name] = handler), options)
  const fire = async ($, name, e = {}) => hooks[name]($, e, async (x) => ({ passed: x }))
  return { hooks, fire }
}

async function temp() {
  return mkdtemp(join(tmpdir(), "claude-monitor-mod-"))
}

const MEASURE = {
  rateLimits: [
    { kind: "five_hour", percentUsed: 23.5, resetsAt: "2027-01-15T10:00:00.000Z" },
    { kind: "seven_day", percentUsed: 41.2 },
    { kind: "Bad Kind", percentUsed: 1 },
    { kind: "spend_limit", percentUsed: "x" },
  ],
  cost: { usd: 1.25 },
  context: { window: 200000, percent: 12 },
  changed: ["rateLimits", "cost"],
}

test("registers the four session events it needs, and nothing else", () => {
  const { hooks } = load()
  assert.deepEqual(Object.keys(hooks).sort(), ["session.end", "session.measure", "session.start", "session.state"])
})

test("a session's start, measurements, state and end are written to <inbox>/mod/<id>.json", async () => {
  const inbox = await temp()
  try {
    const { $, clock } = fake({ env: { WSL_DISTRO_NAME: "Ubuntu 24.04" } })
    const { fire } = load({ inbox })
    const passed = await fire($, "session.start", { cwd: "/somewhere", surface: "terminal" })
    assert.deepEqual(passed, { passed: { cwd: "/somewhere", surface: "terminal" } }) // the event goes on unchanged
    const file = join(inbox, "mod", "sess-1.json")
    let record = JSON.parse(await readFile(file, "utf8"))
    assert.equal(record.format, 1)
    assert.equal(record.source, "mod")
    assert.equal(record.environment, "wsl-Ubuntu_24.04")
    assert.deepEqual(record.state, { status: "idle", waiting_for: null, since: 1_800_000_000_000 })
    assert.deepEqual(record.rate_limits, [])

    clock.t += 5000
    await fire($, "session.measure", MEASURE)
    record = JSON.parse(await readFile(file, "utf8"))
    assert.deepEqual(record.rate_limits, [
      { kind: "five_hour", percent: 23.5, resets_at: Date.parse("2027-01-15T10:00:00.000Z") / 1000 },
      { kind: "seven_day", percent: 41.2, resets_at: null },
    ])
    assert.equal(record.cost_usd, 1.25)
    assert.equal(record.context_percent, 12)
    assert.equal(record.captured_at, 1_800_000_005_000)
    assert.equal(record.measured_at, 1_800_000_005_000)

    clock.t += 1000
    await fire($, "session.state", { status: "waiting", waitingFor: "permission prompt" })
    record = JSON.parse(await readFile(file, "utf8"))
    assert.deepEqual(record.state, { status: "waiting", waiting_for: "permission prompt", since: 1_800_000_006_000 })
    assert.equal(record.measured_at, 1_800_000_005_000) // a state change rewrites the figures, not their time
    assert.equal(record.captured_at, 1_800_000_006_000)
    clock.t += 1000
    await fire($, "session.state", { status: "waiting", waitingFor: "input needed" }) // same status: same start
    record = JSON.parse(await readFile(file, "utf8"))
    assert.equal(record.state.since, 1_800_000_006_000)

    await fire($, "session.end", { reason: "clear" })
    record = JSON.parse(await readFile(file, "utf8"))
    assert.equal(record.ended, true)
    assert.equal(record.cost_usd, 1.25) // the last figures stay

    // /clear: the process goes on under a new id, and no session.start fires for it
    const next = fake({ id: "sess-2" })
    next.clock.t = clock.t + 1000
    await fire(next.$, "session.state", { status: "busy" })
    const second = JSON.parse(await readFile(join(inbox, "mod", "sess-2.json"), "utf8"))
    assert.equal(second.ended, false)
    assert.deepEqual(second.rate_limits, [])
    assert.equal(second.cost_usd, null) // not the previous session's figures
    assert.equal(second.measured_at, null)
    assert.equal(second.state.status, "busy")
    const first = JSON.parse(await readFile(file, "utf8"))
    assert.equal(first.ended, true) // the old session's record stays ended
  } finally {
    await rm(inbox, { recursive: true, force: true })
  }
})

test("the record never carries anything but the listed fields", async () => {
  const record = buildRecord({
    sessionId: "x",
    environment: "linux",
    surface: 3,
    model: null,
    measure: { ...MEASURE, prompt: "secret", messages: ["secret"] },
    state: null,
    since: null,
    ended: false,
    now: 1,
  })
  assert.deepEqual(Object.keys(record).sort(), [
    "captured_at",
    "context_percent",
    "cost_usd",
    "ended",
    "environment",
    "format",
    "measured_at",
    "model",
    "rate_limits",
    "session_id",
    "source",
    "state",
    "surface",
  ])
  assert.ok(!JSON.stringify(record).includes("secret"))
  assert.equal(record.measured_at, null) // no measurement time given
  assert.equal(record.surface, null)
  assert.equal(record.state, null)
  assert.deepEqual(buildRecord({ sessionId: "y", measure: null }).rate_limits, [])
})

test("the inbox: the option, then CLAUDE_MONITOR_INBOX, then bridge.json, then %LOCALAPPDATA%", async () => {
  const config = await temp()
  try {
    assert.equal(await resolveInbox(fake().$, { inbox: "  /given  " }), "/given")
    assert.equal(await resolveInbox(fake({ env: { CLAUDE_MONITOR_INBOX: "/env" } }).$, { inbox: "" }), "/env")
    await mkdir(join(config, "claude-monitor"), { recursive: true })
    await writeFile(join(config, "claude-monitor", "bridge.json"), JSON.stringify({ inbox: "/mnt/c/inbox" }))
    assert.equal(await resolveInbox(fake({ env: { CLAUDE_CONFIG_DIR: config } }).$, {}), "/mnt/c/inbox")
    const home = await temp()
    await mkdir(join(home, ".claude", "claude-monitor"), { recursive: true })
    await writeFile(join(home, ".claude", "claude-monitor", "bridge.json"), JSON.stringify({ inbox: "/from-home" }))
    assert.equal(await resolveInbox(fake({ env: { USERPROFILE: home } }).$, {}), "/from-home")
    await writeFile(join(home, ".claude", "claude-monitor", "bridge.json"), "{broken")
    const windows = fake({ env: { HOME: home, LOCALAPPDATA: "C:\\Users\\me\\AppData\\Local\\" } })
    assert.equal(await resolveInbox(windows.$, {}), "C:\\Users\\me\\AppData\\Local/ClaudeMonitorStreamDock/inbox")
    assert.equal(await resolveInbox(fake().$, undefined), null)
    await rm(home, { recursive: true, force: true })
  } finally {
    await rm(config, { recursive: true, force: true })
  }
})

test("without an inbox or a usable session id nothing is written, and a failing write is harmless", async () => {
  const inbox = await temp()
  try {
    const none = load()
    assert.deepEqual(await none.fire(fake().$, "session.measure", MEASURE), { passed: MEASURE })
    const bad = load({ inbox })
    await bad.fire(fake({ id: "../../etc" }).$, "session.start", {})
    const failing = load({ inbox })
    assert.deepEqual(await failing.fire(fake({ failWrites: true }).$, "session.state", { status: "busy" }), {
      passed: { status: "busy" },
    })
    await assert.rejects(readFile(join(inbox, "mod", "..", "etc.json")))
  } finally {
    await rm(inbox, { recursive: true, force: true })
  }
})

test("a failing Claude Code call never keeps the event from going on", async () => {
  const inbox = await temp()
  try {
    const { $ } = fake()
    $.session.model = async () => {
      throw new Error("not now")
    }
    const { fire } = load({ inbox })
    assert.deepEqual(await fire($, "session.measure", MEASURE), { passed: MEASURE })
    assert.deepEqual(await fire($, "session.start", {}), { passed: {} })
  } finally {
    await rm(inbox, { recursive: true, force: true })
  }
})

test("the surface comes from surfaces() where there is one, else surface()", async () => {
  const inbox = await temp()
  try {
    const modern = fake({ id: "s-new" })
    modern.$.session.surfaces = async () => ["vscode", "mobile"]
    await load({ inbox }).fire(modern.$, "session.state", { status: "idle" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "s-new.json"), "utf8")).surface, "vscode")
    const bare = fake({ id: "s-bare" })
    delete bare.$.session.surface
    await load({ inbox }).fire(bare.$, "session.state", { status: "idle" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "s-bare.json"), "utf8")).surface, null)
  } finally {
    await rm(inbox, { recursive: true, force: true })
  }
})

test("a mod loaded in the middle of a session starts writing at the first event", async () => {
  const inbox = await temp()
  try {
    const { fire } = load({ inbox })
    await fire(fake({ id: "late" }).$, "session.state", { status: "busy" })
    const record = JSON.parse(await readFile(join(inbox, "mod", "late.json"), "utf8"))
    assert.equal(record.state.status, "busy")
  } finally {
    await rm(inbox, { recursive: true, force: true })
  }
})

test("environment names", () => {
  assert.equal(environmentName({ WSL_DISTRO_NAME: "Ubuntu" }), "wsl-Ubuntu")
  assert.equal(environmentName({ OS: "Windows_NT" }), "windows")
  assert.equal(environmentName({ HOME: "/Users/me" }), "darwin")
  assert.equal(environmentName({ HOME: "/home/me" }), "linux")
  assert.equal(environmentName({}), "linux")
})
