/** A clock for tests. Time goes on only in `rest(ms)`, from one timer to the next, and whatever a timer sets going is through before the next one comes. A slow computer changes nothing. */
const timers = new Map(), began = Date.now(), turn = globalThis.setImmediate
let now = 0, count = 0

const set = (act, ms, given, again) => (timers.set(++count, { at: now + Math.max(1, ms || 0), every: again && Math.max(1, ms || 0), act: () => act(...given) }), count)
globalThis.setTimeout = (act, ms, ...given) => set(act, ms, given, false)
globalThis.setInterval = (act, ms, ...given) => set(act, ms, given, true)
globalThis.clearTimeout = globalThis.clearInterval = id => { timers.delete(id) }
Date.now = () => began + now
performance.now = () => now

const through = () => new Promise(done => turn(done))

export async function rest(ms) {
  const until = now + ms
  for (await through(); ; await through()) {
    const [id, next] = [...timers].filter(([, { at }]) => at <= until).sort(([, one], [, other]) => one.at - other.at)[0] ?? []
    if (!next) break
    now = next.at
    if (next.every) next.at += next.every
    else timers.delete(id)
    next.act()
  }
  now = until
}
