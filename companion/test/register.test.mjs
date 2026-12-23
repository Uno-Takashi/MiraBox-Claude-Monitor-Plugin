// Tests of the companion mod with a fake Claude Code: node --test "companion/test/*.test.mjs"
// The fake `$` answers like the mods API types describe (claude-code/mods/types/claude-code.d.ts); every value is
// made up, and every file goes to a temporary folder.
import assert from "node:assert/strict"
import { mkdir, mkdtemp, readdir, readFile, rm, writeFile } from "node:fs/promises"
import { tmpdir } from "node:os"
import { isAbsolute as nativeAbsolute, join } from "node:path"
import { test } from "node:test"

import { buildRecord, environmentName, isAbsolute, register, resolveInbox } from "../hooks/register.js"

// Where the tests run decides which paths are absolute (the temporary folders are C:\\... on Windows).
const PLATFORM_ENV = process.platform === "win32" ? { OS: "Windows_NT" } : {}
const POSIX_ONLY = { skip: process.platform === "win32" && "uses POSIX paths" }

// `cwd`: the session's working folder. As the mods API documents for $.fs, a relative path is resolved under it.
function fake({ env = {}, id = "sess-1", model = "Opus", surface = "terminal", now = 1_800_000_000_000, failWrites = false, cwd = null } = {}) {
  const clock = { t: now }
  const logged = []
  const where = (path) => (nativeAbsolute(path) || cwd === null ? path : join(cwd, path))
  const vars = { ...PLATFORM_ENV, ...env }
  const $ = {
    env: { get: async (name) => vars[name] },
    fs: {
      read: async (path) => readFile(where(path), "utf8"),
      write: async (path, text) => {
        if (failWrites) throw new Error("disk full")
        await mkdir(join(where(path), ".."), { recursive: true })
        await writeFile(where(path), text)
      },
    },
    clock: { now: async () => clock.t },
    session: { id: async () => id, model: async () => model, surface: async () => surface },
    ui: { log: (text) => logged.push(text) },
  }
  return { $, clock, logged }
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

test("a session's start, measurements, state and end are written to <inbox>/mod/<id>.json", POSIX_ONLY, async () => {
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

    await fire($, "session.end", { reason: "clear", sessionId: "sess-1" })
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

test("the inbox: the option, then CLAUDE_MONITOR_INBOX, then bridge.json, then %LOCALAPPDATA%", POSIX_ONLY, async () => {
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
    const windows = fake({ env: { OS: "Windows_NT", HOME: home, LOCALAPPDATA: "C:\\Users\\me\\AppData\\Local\\" } })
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
    const older = fake({ id: "s-old", surface: "terminal" }) // no surfaces(): the older surface() answers
    await load({ inbox }).fire(older.$, "session.state", { status: "idle" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "s-old.json"), "utf8")).surface, "terminal")
    const failing = fake({ id: "s-fail", surface: "desktop" }) // surfaces() fails: surface() still answers
    failing.$.session.surfaces = async () => {
      throw new Error("not here")
    }
    await load({ inbox }).fire(failing.$, "session.state", { status: "idle" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "s-fail.json"), "utf8")).surface, "desktop")
    const odd = fake({ id: "s-odd", surface: "vscode" }) // an answer that is no list: surface() instead
    odd.$.session.surfaces = async () => "terminal"
    await load({ inbox }).fire(odd.$, "session.state", { status: "idle" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "s-odd.json"), "utf8")).surface, "vscode")
    const none = fake({ id: "s-none" }) // nothing draws: an empty list, no surface
    none.$.session.surfaces = async () => []
    await load({ inbox }).fire(none.$, "session.state", { status: "idle" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "s-none.json"), "utf8")).surface, null)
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

test("absolute paths: /... on Linux, macOS and WSL; X:\\ on Windows, never a network or device path", () => {
  const windows = { OS: "Windows_NT" }
  const wsl = { WSL_DISTRO_NAME: "Ubuntu", OS: "Windows_NT" }
  assert.ok(isAbsolute("/home/me/inbox", {}) && isAbsolute("/mnt/c/Users/me/inbox", wsl))
  assert.ok(isAbsolute("C:\\Users\\me\\inbox", windows) && isAbsolute("C:/Users/me", windows))
  for (const [path, env] of [
    ["C:\\Users\\me\\inbox", wsl], // a Windows path pasted into Claude Code in WSL
    ["~/inbox", {}],
    ["%LOCALAPPDATA%\\ClaudeMonitorStreamDock\\inbox", windows],
    ["inbox", {}],
    ["/rooted-on-the-drive", windows],
    ["\\\\server\\share\\inbox", windows], // the mods API's file calls refuse network locations
    ["//server/share/inbox", windows],
    ["\\\\?\\C:\\Users\\me\\inbox", windows],
    ["\\\\.\\C:\\inbox", windows],
    ["", {}],
    [null, {}],
  ]) {
    assert.equal(isAbsolute(path, env), false, String(path))
  }
})

test("a relative inbox is never written inside the project, the next place is used and it is reported once", POSIX_ONLY, async () => {
  const project = await temp()
  const inbox = await temp()
  try {
    const wsl = fake({ cwd: project, env: { WSL_DISTRO_NAME: "Ubuntu", CLAUDE_MONITOR_INBOX: inbox } })
    const { fire } = load({ inbox: "C:\\Users\\me\\AppData\\Local\\ClaudeMonitorStreamDock\\inbox" })
    await fire(wsl.$, "session.state", { status: "busy" })
    await fire(wsl.$, "session.state", { status: "idle" })
    assert.deepEqual(await readdir(project), []) // nothing like `C:\Users\...\inbox/mod/` in the project
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "sess-1.json"), "utf8")).state.status, "idle")
    assert.equal(wsl.logged.length, 1)
    assert.match(wsl.logged[0], /not a local absolute path/)

    const home = fake({ cwd: project, env: { HOME: "/nonexistent-home" } })
    await load({ inbox: "~/inbox" }).fire(home.$, "session.state", { status: "busy" })
    assert.deepEqual(await readdir(project), []) // no folder named "~" either
    assert.equal(home.logged.length, 1)
  } finally {
    await rm(project, { recursive: true, force: true })
    await rm(inbox, { recursive: true, force: true })
  }
})

test("a relative inbox in CLAUDE_MONITOR_INBOX or bridge.json is skipped too", async () => {
  const config = await temp()
  try {
    await mkdir(join(config, "claude-monitor"), { recursive: true })
    await writeFile(join(config, "claude-monitor", "bridge.json"), JSON.stringify({ inbox: "relative/inbox" }))
    const logged = []
    const $ = fake({ env: { CLAUDE_MONITOR_INBOX: "also-relative", CLAUDE_CONFIG_DIR: config } }).$
    assert.equal(await resolveInbox($, {}, (text) => logged.push(text)), null)
    assert.equal(logged.length, 2)
    const relativeConfig = fake({ env: { CLAUDE_CONFIG_DIR: "cfg" } }).$
    assert.equal(await resolveInbox(relativeConfig, {}), null) // a relative configuration folder is not read
    const windows = fake({ env: { OS: "Windows_NT", LOCALAPPDATA: "C:\\Users\\me\\AppData\\Local" } }).$
    assert.equal(
      await resolveInbox(windows, { inbox: "%LOCALAPPDATA%\\ClaudeMonitorStreamDock\\inbox" }),
      "C:\\Users\\me\\AppData\\Local/ClaudeMonitorStreamDock/inbox",
    )
  } finally {
    await rm(config, { recursive: true, force: true })
  }
})

test("session.end marks the session the event names, even when $.session.id() already answers the next one", async () => {
  const inbox = await temp()
  try {
    const { fire } = load({ inbox })
    const first = fake({ id: "old-1" })
    await fire(first.$, "session.measure", MEASURE)
    const during = fake({ id: "new-2" }) // inside the end hook of a /clear
    await fire(during.$, "session.end", { reason: "clear", sessionId: "old-1" })
    const old = JSON.parse(await readFile(join(inbox, "mod", "old-1.json"), "utf8"))
    assert.equal(old.ended, true)
    assert.equal(old.cost_usd, 1.25)
    await fire(during.$, "session.state", { status: "busy" })
    const next = JSON.parse(await readFile(join(inbox, "mod", "new-2.json"), "utf8"))
    assert.equal(next.ended, false) // the new session is never marked ended
    assert.equal(next.cost_usd, null)

    const unbound = load({ inbox })
    await unbound.fire(fake({ id: "x" }).$, "session.end", { reason: "other", sessionId: "never-seen" })
    assert.equal(JSON.parse(await readFile(join(inbox, "mod", "never-seen.json"), "utf8")).ended, true)
    await unbound.fire(fake().$, "session.end", { reason: "other", sessionId: "../../bad" })
    await assert.rejects(readFile(join(inbox, "bad.json")))
    assert.deepEqual(await unbound.fire(fake().$, "session.end", {}), { passed: {} }) // no id: nothing written
  } finally {
    await rm(inbox, { recursive: true, force: true })
  }
})

test("a network inbox on Windows is reported and the plugin's own folder is used", async () => {
  const logged = []
  const windows = fake({ env: { OS: "Windows_NT", LOCALAPPDATA: "C:\\Users\\me\\AppData\\Local" } }).$
  const inbox = await resolveInbox(windows, { inbox: "\\\\nas\\share\\inbox" }, (text) => logged.push(text))
  assert.equal(inbox, "C:\\Users\\me\\AppData\\Local/ClaudeMonitorStreamDock/inbox")
  assert.equal(logged.length, 1)
})
