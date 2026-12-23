import { ask, say, spoken } from './server.js'
import { $, h } from './dom.js'
import { desk, isWall, model, nameOf, pictureAt, show, top, turnedSince, view } from './state.js'
import { act, choose, putOnTop } from './actions.js'
import { allTold, begin, layOut, turn, values } from './live.js'
import { canTry, giveBack, own, set, takeBack } from './dials.js'
import { writings } from './controls.js'
import { drawers, wornBase } from './wearing.js'
import { widest } from './table.js'
import { panel } from './knobs/panel.js'
import { pair } from './knobs/pair.js'

/** What `knobs_of` said last, and for what. Something new is asked once the hand has rested. */
let told = null, asked = '', soon = 0
function knobs() {
  const version = own(), given = version ? {} : desk.touched
  const key = JSON.stringify([spoken(), desk.card.id, model(), desk.sheet?.id, version?.id, version?.state, version?.given_back, turnedSince(version), given, desk.finished])
  if (key !== asked) {
    const first = !told || told.card !== desk.card.id || told.model !== model()
    asked = key
    clearTimeout(soon)
    soon = setTimeout(async () => {
      const { ok, result } = await ask('knobs_of', { sheet: version ? desk.sheet.id : '', card: desk.card.id, model: model(), settings: given })
      if (key !== asked || !ok) return
      told = { ...result, card: desk.card.id, model: model() }
      show()
    }, first ? 0 : 120)
  }
  return told?.card === desk.card.id ? told : null
}
/** A choice of the person, or a picture that took another time than expected, changes the answer though nothing was turned. */
export const askAgain = () => { asked = ''; show() }

/** The picture that lay on top before this one. After a visit from outside nobody remembers, and the one below in the stack is taken. */
const last = new Map()
let lies = {}
const canCompare = version => version?.state === 'done' && version.picture && version.pieces?.length < 2 && version.card === desk.card.id
view(() => {
  const version = top()
  if (!canCompare(version) || lies.sheet === desk.sheet.id && lies.version === version.id) return
  if (lies.sheet === desk.sheet.id) last.set(desk.sheet.id, lies.version)
  lies = { sheet: desk.sheet.id, version: version.id }
})
function versionBefore() {
  const version = top(), versions = desk.sheet?.versions ?? []
  if (!version) return null
  const known = versions.find(other => other.id === last.get(desk.sheet.id))
  if (canCompare(known) && known !== version) return known
  // while a new one is drawn, the one it goes on from lies on top for the eye and there is nothing to go back to
  return versions.slice(0, versions.indexOf(version)).reverse().find(canCompare) ?? null
}

const NOT_COMPARED = ['prompt', 'idea', 'picture', 'begins']
export function before() {
  const version = canCompare(top()) ? top() : null, other = version && versionBefore()
  if (!other) return null
  const names = Object.keys(values()).filter(name => !NOT_COMPARED.includes(name)), of = (one, name) => name === 'model' ? one.choice : one.settings[name]
  const was = Object.fromEntries(names.filter(name => JSON.stringify(of(version, name)) !== JSON.stringify(of(other, name))).map(name => [name, of(other, name)]))
  if (version.prompt !== other.prompt) was.idea = other.idea
  return { version: other.id, picture: pictureAt(nameOf(desk.sheet.id, other.id), other.picture, 640), large: pictureAt(nameOf(desk.sheet.id, other.id), other.picture, widest()), was }
}

const isBlank = () => !own()
export const pickOne = (version, number) => { desk.unsent = false; return act('pick_one', { sheet: desk.sheet.id, version, number }) }
export const door = {
  say, knobs, values, layOut,
  heed: act => view(() => { if (desk.turning && desk.card) act() }),
  outside: () => desk.sheet?.outside ?? null,
  turn(given, { still }) {
    if (still) begin(Object.keys(given))
    if (still && !isBlank()) return turn(given, { still })
    const { model: chosen, ...rest } = given
    chosen ? set(rest, chosen) : set(rest)
  },
  letGo() {},
  async giveBack(names) {
    await giveBack(names)
    // whoever leaves everything to the AI wants to see no numbers elsewhere either
    if (!Object.keys(desk.touched).length && !desk.model && desk.depth !== 'first') choose({ depth: 'first' })
  },
  undo: () => desk.letGo && takeBack,
  before,
  putBefore: () => putOnTop(versionBefore()?.id),
  holdBefore(on) {
    const view = document.querySelector('.picture .view')
    view?.querySelector('.held-over')?.remove()
    const its = on && view && before()
    if (its) view.append(h('img', { class: 'held-over', src: its.large, alt: '' }))
  },
  canTryFive: () => canTry() && !desk.card.page && desk.card.gives !== 'drafts' && !isWall(top()),
  async tryFive(setting, style = '', given = []) {
    await allTold(true)
    const drawn = await act('try_values', { setting, sheet: desk.sheet.id, ...style && { style }, ...given.length && { values: given } })
    if (!drawn) return
    desk.unsent = false
    $('table').scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  },
  async drawAtOnce(on) {
    if (told) told = { ...told, takes: { ...told.takes, at_once: on } }
    show()
    if (await act('draw_at_once', { on })) askAgain()
  },
  openStyles: () => drawers('style'),
  others: () => desk.offers.has('open_training') ? [{ name: say('desk.teach'), act: () => { location.href = '/underlight/training/' } }] : [],
  extra: () => [...writings(), ...wornBase()],
  key: () => desk.turning && door.button
}

export const rulers = panel(door)
export const compared = pair(door)

const ROOM = 190, body = document.body, table = $('table'), work = $('work')
/** The picture before lies whole below the sheet with the words where that leaves room, else as a strip under the new one. Settled when the sheet opens, with the window, and with the number of rulers. */
let settled = ''
view(() => {
  const strip = desk.turning && !body.classList.contains('paired') && document.querySelector('.picture > .under')
  if (strip && compared.parentElement !== strip) strip.append(compared)
  compared.classList.toggle('knob-whole', body.classList.contains('paired'))
  if (!desk.turning) return void (settled = '', body.classList.remove('paired'))
  const key = [innerWidth, innerHeight, rulers.querySelectorAll('.knob').length, Boolean(top()?.picture)].join()
  if (key === settled) return
  setTimeout(() => {
    const [room, sheet, picture] = [table, work, document.querySelector('.picture') ?? work].map(place => place.getBoundingClientRect())
    settled = key
    // in a narrow pane there is room below the picture, elsewhere below the words
    body.classList.toggle('paired', sheet.top < room.top + 8 && Boolean(top()?.picture) && room.bottom - (innerWidth > 680 ? sheet : picture).bottom > ROOM)
    show()
  })
})
addEventListener('resize', () => desk.turning && show())
