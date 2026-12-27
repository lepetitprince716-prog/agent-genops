const EVERY = 100, HOLDS = 2000, AGAIN = 1500

/** One page's side of a sheet that several hands turn. `send(message)` posts to `turn_by_hand` and returns its answer, null when nobody answered, or
 *  `{ refused }`. `holds()`: the finger is down, however still it lies. `changed(answered)` is called when what the server knows has changed;
 *  `answered`: by this page's own hand, so only what a model cannot do comes back as another value. The page of the desk and ComfyUI's editor use the same one. */
export function hands({ send, changed, holds = () => false }) {
  const me = Math.random().toString(36).slice(2), mine = new Map()
  let news = { sheet: '', turns: -1, turned: {}, outside: null, version: '' }, waiting = {}, rulers = [], going = false, last = 0, clock = 0, lost = 0

  const due = () => { if (!going && !clock && (Object.keys(waiting).length || rulers.length)) clock = setTimeout(post, Math.max(0, last + EVERY - Date.now())) }

  async function post() {
    clock = 0
    const { sheet } = news, settings = waiting, laid = rulers
    const names = Object.keys(settings), sent = names.map(name => mine.get(name)), still = names.length > 0 && sent.some(its => its?.still)
    waiting = {}
    rulers = []
    going = true
    last = Date.now()
    const answer = await send({ sheet, settings, still, hand: me, ...laid.length && { rulers: laid } })
    going = false
    if (sheet !== news.sheet) return due()
    if (!answer) {
      waiting = { ...settings, ...waiting }
      rulers = rulers.length ? rulers : laid
      last = Date.now() + AGAIN
      return due()
    }
    names.forEach((name, i) => { if (mine.get(name) === sent[i] && !sent[i]?.still) mine.delete(name) })
    if (answer.refused) changed()
    else take(answer, true)
    due()
  }

  /** News of the sheet in front from anywhere. Older news than what is known is left aside, also when it comes late. */
  function take(told, answered = false) {
    if (told.sheet !== news.sheet) mine.clear(), waiting = {}, rulers = [], clearTimeout(clock), clock = 0
    else if (told.turns < news.turns) return false
    news = { sheet: told.sheet, version: told.version, turned: told.turned ?? {}, outside: told.outside ?? null, turns: told.turns }
    changed(answered)
    return true
  }

  function turn(values, { still = false } = {}) {
    clearTimeout(lost)
    for (const [name, value] of Object.entries(values)) mine.set(name, { value, still })
    waiting = { ...waiting, ...values }
    if (still) lost = setTimeout(() => goOn(holds()), HOLDS)
    due()
  }

  /** The finger is up. The last value goes out once more, so that everybody knows it is the last. */
  const rest = () => goOn(false)

  function goOn(still) {
    const held = [...mine].filter(([, its]) => its.still)
    if (held.length) turn(Object.fromEntries(held.map(([name, { value }]) => [name, value])), { still })
  }

  return {
    take, turn, rest,
    layOut(names) { rulers = names; due() },
    news: () => news,
    /** What this page's own hand set and nobody has confirmed yet. */
    own: name => mine.get(name),
    names: () => [...mine.keys()],
    busy: () => [...mine.values()].some(its => its.still)
  }
}
