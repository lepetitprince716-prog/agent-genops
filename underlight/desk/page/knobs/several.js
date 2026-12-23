import { sign } from './pencil.js'
import { same } from './places.js'
import { button, el } from './ruler.js'
import { slim } from './slim.js'

/** What a card has one or more of, such as its lamps: which one is in the hand, one more, one less, and low rulers for that one.
 *  `turn(values, still)` as in the panel, `letGo()` when a turn has ended, `pick(on, name, act, seed)` makes a word with a ring around it. */
export function several({ door, turn, letGo, pick }) {
  const which = el('div', 'knob-which'), rows = el('div', 'knob-rows'), element = el('div', 'knob-several', which, rows)
  let made = [], known = '', named = '', held = 0, list = '', now = {}, was = [], before = []

  const lies = () => now[list].value
  const start = id => {
    const drawn = was[held]?.[id]
    return drawn === undefined || same(drawn, lies()[held][id]) ? before[held]?.[id] ?? drawn : drawn
  }
  function rowOf({ id, name, low, high, ends }) {
    const put = (value, still) => turn({ [list]: lies().map((one, place) => place === held ? { ...one, [id]: value } : one) }, still)
    const go = value => { put(value, false); letGo() }
    return { id, ...slim({ name, ends, low, high, back: '', turned: value => put(value, true), rested: go, letGo: () => start(id) === undefined || go(start(id)) }) }
  }

  function picks(places) {
    const count = lies().length, next = places[count], { away } = places[count - 1]
    const lay = (list_, place) => { held = place; turn({ [list]: list_ }, false); letGo() }
    return [
      ...places.slice(0, count).map((_, place) => pick(place === held, places[place].name, () => { held = place; show() }, 23 + place * 17)),
      next && button('knob-choice', () => lay([...lies(), { ...next.begins }], count), sign('plus'), el('span', '', next.name)),
      away && button('knob-choice', () => lay(lies().toSpliced(held, 1), 0), sign('less'), el('span', '', away))
    ].filter(Boolean)
  }

  function show() {
    const told = door.knobs(), all = (told?.knobs ?? []).filter(knob => knob.of)
    now = door.values()
    list = all[0]?.of ?? ''
    element.hidden = !now[list]?.value?.length
    if (element.hidden) return
    was = now[list].was ?? []
    before = door.before()?.was[list] ?? []
    held = Math.min(held, lies().length - 1)
    const mine = all.filter(knob => knob.at === held), wanted = JSON.stringify([mine, document.documentElement.lang])
    if (made.some(row => row.busy())) return
    if (wanted !== known) known = wanted, made = mine.map(rowOf), rows.replaceChildren(...made.map(row => row.element))
    const names = JSON.stringify([told.places[list], held, lies().length])
    if (names !== named) named = names, which.replaceChildren(...picks(told.places[list]))
    for (const row of made) {
      const value = lies()[held][row.id], from = start(row.id)
      row.set(value, from ?? value, now[list].held && from !== undefined && !same(from, value))
    }
  }
  return { element, show, busy: () => made.some(row => row.busy()) }
}

/** What was different, in words. Where a whole one came or went, or much of it, its name is enough. */
export function differentIn({ knobs, places }, list, was = [], now = [], says) {
  return places[list].flatMap(({ name }, at) => {
    const [one, other] = [was[at], now[at]]
    if (!one && !other) return []
    if (!one || !other) return [says.whole(name, Boolean(one))]
    const others = knobs.filter(knob => knob.of === list && knob.at === at && !same(one[knob.id], other[knob.id]))
    return others.length > 2 ? [name] : others.map(knob => says.value(name, knob, one[knob.id]))
  })
}
