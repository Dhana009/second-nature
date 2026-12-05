/**
 * second-nature's link to plugboard's hub (mods-hub); plugboard is credited in ../NOTICE-plugboard.md
 *
 * Once session start has returned, second-nature says hello to the hub (name and version; its userConfig settings
 * then show on the hub's Home) and, when a job's heartbeat is stale, posts one `error` notice naming each stopped job
 * (decisions 0025 and 0033). Which jobs are stale comes from the door's `health` action, so the stale rules stay in
 * one place (memory/heartbeat.py). Without the hub, every call below falls back: the hello does nothing and the
 * notice is a toast. The memory itself stays in the Python hooks (hooks/session_start.py, hooks/search_on_prompt.py).
 *
 * Contract: plugboard's docs/PLUG_IN.md and docs/MOD_CONTRACT.md. Decision: docs/decisions/0033-plug-into-plugboard.md.
 * The hub-client region below is copied from plugboard (MIT, built on claude-mods by Plagemes; see
 * ../NOTICE-plugboard.md); never edit it here.
 */
import type { EngineInterface, Register } from 'claude-code'

const MOD = 'second-nature'
// Under the 10 s session.start budget; the door's health read takes well under a second.
const HEALTH_TIMEOUT_MS = 8_000
// Before the install: the health check is not run; one line points to setup.
const NOT_READY = 'second-nature: not ready yet, see /second-nature:setup'

/** The version in this plugin's plugin.json. */
async function pluginVersion($: EngineInterface): Promise<string> {
  const manifest = JSON.parse(await $.fs.read(`${$.plugin.root}/.claude-plugin/plugin.json`)) as { version?: unknown }
  return typeof manifest.version === 'string' ? manifest.version : 'unknown'
}

/** Whether the folder holds an entry of this name. */
async function holds($: EngineInterface, folder: string, name: string): Promise<boolean> {
  try {
    return (await $.fs.list(folder)).some(entry => entry.name === name)
  } catch {
    return false
  }
}

/**
 * The plugin's own Python in its data folder (CLAUDE_PLUGIN_DATA, as its command hooks get it): venv/bin/python, or
 * venv/Scripts/python.exe on Windows; undefined until scripts/hook.sh has installed it. Run directly, never through a
 * shell: on Windows sh may not be on this process's PATH (docs/design/cross-platform.md 1.4, as search-once's hub.tsx).
 */
async function pluginPython($: EngineInterface): Promise<string | undefined> {
  const data = (await $.process.hookEnv()).CLAUDE_PLUGIN_DATA ?? ''
  if (data === '') return undefined
  if (await holds($, `${data}/venv/bin`, 'python')) return `${data}/venv/bin/python`
  if (await holds($, `${data}/venv/Scripts`, 'python.exe')) return `${data}/venv/Scripts/python.exe`
  return undefined
}

/** One line per stale job, from the door's health action; a line saying so when the door does not answer. */
async function staleLines($: EngineInterface): Promise<string[]> {
  const python = await pluginPython($)
  if (python === undefined) return [NOT_READY]
  const run = await $.process.run([python, `${$.plugin.root}/memory/door.py`, 'health'], { timeoutMs: HEALTH_TIMEOUT_MS })
  let answer: { ok?: unknown, lines?: unknown, error?: unknown } = {}
  try {
    answer = JSON.parse(run.stdout) as typeof answer
  } catch {
    answer = {}
  }
  if (answer.ok !== true || !Array.isArray(answer.lines)) {
    const why = typeof answer.error === 'string' ? answer.error : `exit ${String(run.exitCode)}`
    return [`second-nature: the health check did not answer (${why})`]
  }
  return answer.lines.filter((line): line is string => typeof line === 'string')
}

/** Says hello to the hub, then sends one error notice when a job has stopped. */
async function startUp($: EngineInterface): Promise<void> {
  await hubHello($, { version: await pluginVersion($) })
  const lines = await staleLines($)
  if (lines.length === 0 || (lines.length === 1 && lines[0] === NOT_READY)) return
  await hubNotify($, {
    level: 'error',
    title: 'second-nature: a memory job has stopped',
    body: lines.join('\n').slice(0, 2000),
  })
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    afterStart($, MOD, () => startUp($))
    return next(e)
  })
}

// #region @vendored shared/hub-client.ts sha256:a4c4b17ed1a4: edit the source, then run `node scripts/sync-shared.mjs`.
// mods-hub client (docs/MOD_CONTRACT.md): uses the hub when it is installed, keeps working when it is not.

type HubMods = EngineInterface['mods']

/** Publishes an event on the hub's bus; false when there is no hub or it refused the event. */
async function hubPublish($: EngineInterface, input: Parameters<HubMods['publish']>[0]): Promise<boolean> {
  try {
    await $.mods.publish(input)
    return true
  } catch {
    return false
  }
}

/**
 * Routes a notification through the hub (channels, silent, night, presence), or shows it as a toast when there is
 * no hub: `title — body`, for `fallback.timeoutMs` when given (the toast's own option).
 */
async function hubNotify($: EngineInterface, input: Parameters<HubMods['notify']>[0], fallback: { timeoutMs?: number } = {}): Promise<void> {
  try {
    await $.mods.notify(input)
  } catch {
    const text = input.body === undefined || input.body === '' ? input.title : `${input.title} — ${input.body}`
    if (fallback.timeoutMs === undefined) $.ui.toast(text)
    else $.ui.toast(text, { timeoutMs: fallback.timeoutMs })
  }
}

/** The global mode (presence, silent, night, interaction), or undefined when there is no hub. */
async function hubMode($: EngineInterface): Promise<Awaited<ReturnType<HubMods['mode']>> | undefined> {
  try {
    return await $.mods.mode()
  } catch {
    return undefined
  }
}

/** Announces this mod to the hub, with its panel tab when it has one; call once from `session.start`. */
async function hubHello($: EngineInterface, hello: Parameters<HubMods['hello']>[0], tab?: Parameters<HubMods['registerTab']>[0]): Promise<boolean> {
  try {
    await $.mods.hello(hello)
    if (tab !== undefined) await $.mods.registerTab(tab)
    return true
  } catch {
    return false
  }
}

/** Opens the shared panel on this mod's tab; false when there is no hub (open your own pane then). */
async function hubShowTab($: EngineInterface, id: string): Promise<boolean> {
  try {
    return (await $.mods.showTab({ id })).isPlaced
  } catch {
    return false
  }
}

/**
 * Stops, pauses or resumes the automatic work (`control.stop` / `control.pause` / `control.resume`) in this session
 * or, with `scope: 'all'`, in every session; false when there is no hub (stop what you run yourself then).
 */
async function hubStop($: EngineInterface, input: Parameters<HubMods['stop']>[0]): Promise<boolean> {
  try {
    await $.mods.stop(input)
    return true
  } catch {
    return false
  }
}

/** Puts a fact on the hub's blackboard as `<this mod>.<name>`; false when there is no hub or it refused the fact. */
async function hubShareFact($: EngineInterface, input: Parameters<HubMods['share']>[0]): Promise<boolean> {
  try {
    await $.mods.share(input)
    return true
  } catch {
    return false
  }
}

/** A fact from the hub's blackboard by its full key (`stack-detector.stack`); undefined when there is no hub or no such fact. */
async function hubReadFact($: EngineInterface, key: string): Promise<Awaited<ReturnType<HubMods['read']>> | undefined> {
  try {
    return (await $.mods.read({ key })) ?? undefined
  } catch {
    return undefined
  }
}

/** Whether the shared panel shows tab `id` now; read while drawing, it subscribes the drawing. */
async function hubTabIs($: EngineInterface, id: string): Promise<boolean> {
  const { value } = await $.state.get({ plugin: 'mods-hub', key: 'tab' })
  return value === id
}
/**
 * Runs a mod's start-up work (the hub hello, a first scan, loading what it keeps) once `session.start` has returned,
 * after a short delay staggered by the mod's name (0.15–1.35 s), so ~200 mods sharing one hooks worker do not all wait
 * on the hub, a process or the disk inside the session.start chain (`ran past its 10s budget`). A failure is logged
 * to the debug log. Call it from `session.start` in place of `await work()`; never await the hub there
 * (scripts/check-startup.mjs).
 */
function afterStart($: EngineInterface, mod: string, work: () => Promise<unknown>): void {
  let hash = 7
  for (let i = 0; i < mod.length; i += 1) hash = (hash * 31 + mod.charCodeAt(i)) % 1_200
  $.clock.after(150 + hash, () => {
    void work().catch(error => $.ui.log(`${mod}: start-up work failed: ${error instanceof Error ? error.message : String(error)}`, { to: 'debug' }))
  })
}
// #endregion @vendored shared/hub-client.ts
