import { hands } from './hands.js'
import { ask, hear, listening } from './server.js'
import { desk, drewWith, followTop, listenToHand, model, nameOf, show, turnedSince } from './state.js'
import { act, lift } from './actions.js'
import { dials, own, valueOf } from './dials.js'

const PERSON = 'person', STEPS = 50, IN_HAND = ['hand', 'connecting', 'slipOn', 'lampOn', 'lettersOn', 'coloursOn', 'linesOn', 'partsOn', 'largerOn', 'paperOn', 'gradeOn', 'movesOn', 'rowOn', 'apartOn', 'keepsOn', 'savingOn']
const acts = new Set(), steps = []

let down = false
/** Whether a finger or a button of the mouse is on the page. */
export const isDown = () => down
const table = hands({
  holds: () => down,
  changed() {
    const { version, turned, outside, turns } = table.news()
    for (const sheet of new Set([desk.sheet, desk.heard[desk.sheet?.id]])) {
      const its = sheet?.versions.find(other => other.id === version)
      if (!its || turns < sheet.turns) continue
      its.turned = turned
      Object.assign(sheet, { outside, turns })
    }
    followTop()
    tell()
  },
  async send(message) {
    const given = { ...message, card: desk.card.id }, { ok, closed, result, trouble } = await ask('turn_by_hand', given)
    // a value that springs back says why
    if (trouble && !closed) desk.trouble = { ...trouble, tried: 'turn_by_hand', given }
    else if (ok && desk.trouble?.tried === 'turn_by_hand') desk.trouble = null
    return ok ? result : closed ? null : { refused: trouble }
  }
})

/** Called when a sheet, a version of it or another card lies on the table. What this page's own hand set and nobody confirmed yet stays. */
export function follow() {
  const version = own(), { sheet } = desk
  if (!sheet || !version) return
  table.take({ sheet: sheet.id, version: version.id, turned: version.turned ?? {}, outside: sheet.outside, turns: sheet.turns ?? 0 })
}

listenToHand(() => table.names().map(name => [name, table.own(name).value]))
export const isBusy = () => table.busy()

/** Words for the model that were just changed reach the sheet before it is drawn. */
export async function allTold(everything = false) {
  for (let left = 30; left && (table.own('prompt') || everything && table.names().length); left--) await new Promise(done => setTimeout(done, 50))
}

/** `{ cfg: { value, was, by, why, held, turned, outside } }` for the sheet on the table. */
export function values() {
  const version = own(), turned = turnedSince(version), outside = desk.sheet?.outside
  const all = new Set([...dials().map(({ id }) => id), ...desk.card.settings.filter(({ kind, stands_for }) => kind !== 'words' && !stands_for).map(({ id }) => id), ...valueOf('styles') ? ['styles'] : []])
  const differs = (one, other) => JSON.stringify(one) !== JSON.stringify(other)
  const chosen = { value: model(), was: version?.choice ?? model(), by: turned.model?.by ?? '', why: turned.model?.why ?? '', held: Boolean(desk.model), turned: Boolean(version) && model() !== version.choice, outside: !outside || outside.includes('model') }
  return Object.fromEntries([['model', chosen], ...[...all].map(name => {
    const its = turned[name], mine = table.own(name), value = valueOf(name), was = version?.given_back?.[name] ?? drewWith(version)[name] ?? (version ? dials().find(({ id }) => id === name)?.tested : value)
    return [name, { value, was, by: mine ? PERSON : its?.by ?? '', why: mine ? '' : its?.why ?? '', held: Boolean(mine) || name in desk.touched, turned: differs(value, was) || Boolean(its), outside: !outside || outside.includes(name) }]
  })])
}

/** The person's hand turns values. `still` while the finger is down. On a card that has drawn nothing here yet the page keeps them until it draws. */
export function turn(given, { still = false } = {}) {
  const version = own()
  if (!still) keepStep(given)
  if (version) {
    const now = desk.words, { sheet, version: known } = table.news()
    if (sheet !== desk.sheet.id || known !== version.id) follow()
    table.turn(given, { still })
    desk.words = now
    followTop()
  }
  if (!still) desk.unsent = true
  tell()
}

/** Exactly these lie there to be turned. None: those of the card. */
export function layOut(names) {
  follow()
  table.layOut(names?.length ? names : ['usual'])
}

/** `act(values)` now and whenever a value has changed. Returns a function that ends it. */
export function heed(act) {
  acts.add(act)
  if (desk.card) act(values())
  return () => acts.delete(act)
}

function tell() {
  show()
  const now = acts.size ? values() : null
  for (const act of acts) act(now)
}

let before = {}
/** What a value was before the hand came, for the step back. */
export const begin = names => { for (const name of names) before[name] ??= valueOf(name) }
function keepStep(given) {
  const step = Object.fromEntries(Object.keys(given).filter(name => name in before && before[name] !== given[name]).map(name => [name, before[name]]))
  if (Object.keys(step).length) steps.push({ sheet: desk.sheet?.id, step })
  if (steps.length > STEPS) steps.shift()
  before = {}
}

/** After a lost connection or a sleep nobody knows what was missed. */
export const readAgain = () => desk.sheet && !desk.closed && lift(desk.sheet.id, { stay: true })

hear('turned', told => {
  // What an AI turns or lays out is seen at once, unless a tool is in the hand.
  const byAi = Object.values(told.turned).some(({ by }) => by !== PERSON), laidOut = told.outside && String(told.outside) !== String(desk.sheet?.outside)
  if (told.sheet === desk.sheet?.id && own()?.id === told.version && (byAi || laidOut) && !IN_HAND.some(name => desk[name]) && !desk.stage) desk.turning = true
  for (const sheet of new Set([desk.sheet, desk.heard[told.sheet]])) {
    const its = sheet?.id === told.sheet && sheet.versions.find(version => version.id === told.version)
    if (its && told.turns >= (sheet.turns ?? 0)) { its.turned = told.turned; Object.assign(sheet, { outside: told.outside, turns: told.turns }) }
  }
  if (told.sheet === desk.sheet?.id && told.version === own()?.id) table.take(told)
  if (told.hand && desk.stays && told.sheet === desk.sheet?.id && told.version !== desk.stays) desk.wentOn = nameOf(told.sheet, told.version)
  after(told)
})

let after = () => {}
/** `act(told)` when somebody turned something and the sheet here knows it. */
export const afterTurned = act => { after = act }

/** Heed the finger, the step back and the moment this page is seen again. */
export function watch() {
  document.addEventListener('visibilitychange', () => { if (!document.hidden && listening()) readAgain() })
  document.addEventListener('resume', readAgain)
  addEventListener('pointerdown', () => { down = true }, true)
  for (const event of ['pointerup', 'pointercancel', 'blur']) addEventListener(event, ({ target }) => { if (event !== 'blur' || target === window) { down = false; setTimeout(() => { table.rest(); show() }) } }, true)
  addEventListener('keydown', stepBack)
}

function stepBack(event) {
  if (event.key.toLowerCase() !== 'z' || event.shiftKey || !(event.ctrlKey || event.metaKey) || event.target.closest('textarea, input:not([type=range]):not([type=radio]):not([type=checkbox])')) return
  const last = steps.pop()
  if (!last || last.sheet !== desk.sheet?.id) return
  event.preventDefault()
  desk.touched = { ...desk.touched, ...last.step }
  turn(last.step)
}
