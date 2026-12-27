import { ask, say, spoken } from './server.js'
import { $, h } from './dom.js'
import { desk, drewWith, isBroken, isGoing, isWall, model, nameOf, pictureAt, pictureUnder, show, top, turnedSince, view } from './state.js'
import { act, choose, draw, putOnTop, sendOrKeep, stop } from './actions.js'
import { allTold, begin, layOut, turn, values } from './live.js'
import { canTry, giveBack, nameOfDial, own, set, stylesWith, takeBack, tried, valueOf } from './dials.js'
import { writings } from './controls.js'
import { drawers, modelRow } from './wearing.js'
import { widest } from './table.js'
import { sample } from './models.js'
import { canGive, give } from './given.js'
import { panel } from './knobs/panel.js'
import { pair } from './knobs/pair.js'
import { hang } from './knobs/hang.js'
import { isBatch } from './brothers.js'

/** What `knobs_of` said last, and for what. Something new is asked once the hand has rested. */
let told = null, asked = '', soon = 0
function knobs() {
  const version = own(), given = version ? {} : desk.touched, sheet = version ? desk.sheet.id : ''
  const key = JSON.stringify([spoken(), desk.card.id, model(), desk.sheet?.id, version?.id, version?.state, version?.given_back, turnedSince(version), given, desk.finished])
  if (key !== asked) {
    const first = !told || told.card !== desk.card.id || told.model !== model()
    asked = key
    clearTimeout(soon)
    soon = setTimeout(async () => {
      const { ok, result } = await ask('knobs_of', { sheet, card: desk.card.id, model: model(), settings: given })
      if (key !== asked || !ok) return
      told = { ...result, card: desk.card.id, model: model() }
      show()
    }, first ? 0 : 120)
  }
  return told?.card === desk.card.id ? told : null
}
/** What can be turned on a version of another card, such as the one that grades, whose rulers lie on the picture and not here. */
const elsewhere = new Map()
function knobsOf({ card, choice }) {
  if (card === desk.card.id) return knobs()
  const key = [spoken(), desk.sheet.id, card, choice].join()
  if (!elsewhere.has(key)) {
    elsewhere.set(key, null)
    ask('knobs_of', { sheet: desk.sheet.id, card, model: choice }).then(({ ok, result }) => { elsewhere.set(key, ok ? result : { knobs: [] }); show() })
  }
  return elsewhere.get(key)
}
/** The words the next picture is drawn with, where a style that was put on or taken off changes those that stand here. */
export function wordsAs(written) {
  const since = turnedSince(own()), its = since.styles || since.model || desk.touched.styles || desk.model ? knobs()?.words : null
  return its?.from === written ? its.to : written
}
/** A choice of the person, or a picture that took another time than expected, changes the answer though nothing was turned. */
export const askAgain = () => { asked = ''; show() }

/** The picture that lay on top before this one. After a visit from outside nobody remembers, and the one below in the stack is taken. */
const last = new Map()
let seen = {}
const canCompare = version => version?.state === 'done' && version.picture && version.pieces?.length < 2 && version.card === desk.card.id
view(() => {
  const version = top()
  if (!canCompare(version) || seen.sheet === desk.sheet.id && seen.version === version.id) return
  if (seen.sheet === desk.sheet.id) last.set(desk.sheet.id, seen.version)
  seen = { sheet: desk.sheet.id, version: version.id }
})
function versionBefore() {
  const version = top(), versions = desk.sheet?.versions ?? []
  if (!version) return null
  const known = versions.find(other => other.id === (isBroken(version) ? seen.sheet === desk.sheet.id && seen.version : last.get(desk.sheet.id)))
  if (canCompare(known) && known !== version) return known
  // while a new one is drawn, the one it goes on from lies on top for the eye and there is nothing to go back to
  return versions.slice(0, versions.indexOf(version)).reverse().find(canCompare) ?? null
}

const NOT_COMPARED = ['prompt', 'idea', 'picture', 'begins']
/** Of a picture that did not come the values before are told too. The picture before lies there by itself then: `alone`. */
export function before() {
  const alone = isBroken(top()), version = alone || canCompare(top()) ? top() : null, other = version && versionBefore()
  if (!other) return null
  const names = Object.keys(values()).filter(name => !NOT_COMPARED.includes(name)), of = (one, name) => name === 'model' ? one.choice : drewWith(one)[name]
  const was = Object.fromEntries(names.filter(name => JSON.stringify(of(version, name)) !== JSON.stringify(of(other, name))).map(name => [name, of(other, name)]))
  if (version.prompt !== other.prompt) was.idea = other.idea
  return { alone, version: other.id, picture: pictureAt(nameOf(desk.sheet.id, other.id), other.picture, 640), large: pictureAt(nameOf(desk.sheet.id, other.id), other.picture, widest()), was }
}

/** Where to look first: the first face, once it is found. It costs a moment on the processor, so it is asked once for a picture. */
const faces = new Map()
function lookAt(version) {
  const its = pictureUnder(version), name = its && `${desk.sheet.id}/${its.id}`
  if (!its || !desk.offers.has('find_parts')) return null
  if (!faces.has(name)) {
    faces.set(name, null)
    ask('find_parts', { sheet: desk.sheet.id, version: its.id }).then(({ ok, result }) => {
      const found = ok && (result.places.find(place => place.part === 'face') ?? result.places[0])
      if (!found) return
      const [left, top, right, bottom] = found.box
      faces.set(name, { x: (left + right) / 2, y: (top + bottom) / 2 })
      show()
    })
  }
  return faces.get(name)
}

/** The strip of five as it is now. */
function five({ id }) {
  const version = desk.sheet?.versions.find(other => other.id === id), pieces = version ? tried(version) : [], its = pieces.length ? knobsOf(version) : null
  if (!its) return null
  const { style, ...facts } = pieces[0].facts, setting = style ? 'strength' : Object.keys(facts)[0], several = Object.keys(facts).length > 1
  const value = several ? 'size' : setting, known = its.knobs.find(knob => knob.id === value && (!style || knob.style === style))
  const knob = known && known.kind !== 'size' && known.kind !== 'seed' ? known : { id: value, kind: 'choice', name: known?.name ?? nameOfDial(value), title: '' }
  const drawing = isUnderWay(version), going = drawing && desk.progress[nameOf(desk.sheet.id, id)] || {}, first = pieces.findIndex(piece => !piece.file) + 1
  const pictures = pieces.map((piece, place) => {
    const number = place + 1, name = nameOf(desk.sheet.id, id), isNow = drawing && !piece.file && number === (going.place ?? first)
    return {
      number, value: style ? piece.facts.strength : several ? Object.values(facts).length && Object.values(piece.facts).join(' × ') : piece.facts[setting],
      src: piece.file && `${pictureAt(name, piece.file, 960)}&number=${number}`, drawing: isNow, share: isNow ? going.ofPlace ?? 0 : 0,
      preview: isNow && going.preview ? `/underlight/preview/${desk.sheet.id}?number=${going.preview}` : ''
    }
  })
  if (knob.kind === 'number') pictures.sort((one, other) => one.value - other.value)
  const under = pictureUnder(version), now = style ? version.settings.styles?.find(one => one.name === style)?.strength : several ? '' : drewWith(version)[setting]
  const [width, height] = ['width', 'height'].map(side => pieces[0].facts[side] || drewWith(version)[side] || version[side] || under?.[side])
  return { knob, value: now, drawing, pictures, ratio: width / height || 1, look: lookAt(version) }
}

/** For a strip of a card that has its rulers in a tool of its own, such as the colours. */
const drawFor = ({ card, idea, settings }, given) => {
  const { takes } = desk.cards.find(({ id }) => id === card)
  return sendOrKeep('draw', { card, idea, sheet: desk.sheet.id, settings: { ...Object.fromEntries(Object.entries(settings).filter(([name]) => name in takes)), ...given } })
}

const isBlank = () => !own(), isUnderWay = isGoing, LONGEST = 120
export const door = {
  say, knobs, values, layOut,
  heed: act => view(() => { if (desk.card) act() }),
  outside: () => desk.sheet?.outside ?? null,
  turn(given, { still }) {
    if (still) begin(Object.keys(given))
    if (still && !isBlank()) return turn(given, { still })
    const { model: chosen, ...rest } = given, styles = chosen && chosen !== own()?.choice && !valueOf('styles')?.length ? stylesWith(chosen) : []
    chosen ? set({ ...styles.length && { styles }, ...rest }, chosen) : set(rest)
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
  // where a picture takes a moment only, the word stays while it is drawn, or it would blink with every turn
  canTryFive: () => !desk.card.page && desk.card.gives !== 'drafts' && !isWall(top()) && (canTry() || Boolean(told?.takes.quick) && isUnderWay(top()) && desk.words === own()?.idea && model() === own().choice),
  async tryFive(setting, style = '', given = []) {
    await allTold(true)
    for (let left = LONGEST; left && isUnderWay(top()); left--) await new Promise(done => setTimeout(done, 100))
    if (!desk.sheet) return
    const drawn = await act('try_values', { setting, sheet: desk.sheet.id, ...style && { style }, ...given.length && { values: given } })
    if (!drawn) return
    desk.unsent = false
    $('table').scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  },
  five,
  stop: () => stop(desk.sheet.id),
  pickOne: (number, { id }) => { desk.unsent = false; return act('pick_one', { sheet: desk.sheet.id, version: id, number }) },
  /** The picture from before is on top again; the five stay in the way. */
  async closeFive({ id }) {
    const version = desk.sheet.versions.find(other => other.id === id), under = pictureUnder(version)
    if (isUnderWay(version)) await stop(desk.sheet.id)
    if (under) await putOnTop(under.id)
  },
  async drawWith(version, knob, value) {
    await door.closeFive(version)
    const its = desk.sheet?.versions.find(other => other.id === version.id)
    if (its && its.card !== desk.card.id) return drawFor(its, { [knob.id]: value })
    set(knob.style ? { styles: valueOf('styles').map(style => style.name === knob.style ? { ...style, strength: value } : style) } : { [knob.id]: value })
    await allTold(true)
    // where letting go draws, it has begun already
    if (!door.knobs()?.takes.at_once) await draw()
  },
  async drawAtOnce(on) {
    if (told) told = { ...told, takes: { ...told.takes, at_once: on } }
    show()
    if (await act('draw_at_once', { on })) askAgain()
  },
  face: (knob, value) => knob.id === 'model' ? sample(desk.card, one => one.id === value) : null,
  openStyles: () => drawers('style'),
  wearsStyles: () => !desk.card.page,
  others: () => desk.card.page ? [] : [desk.offers.has('open_training') && { name: say('desk.teach'), act: () => { location.href = '/underlight/training/' } }, canGive(desk.card) && { name: say('desk.give'), act: () => give(desk.card, model()) }].filter(Boolean),
  first: modelRow,
  extra: writings
}

const whileTurning = { ...door, heed: act => view(() => { if (desk.turning && desk.card) act() }), key: () => desk.turning && door.button }
export const rulers = panel(whileTurning)
export const compared = pair(whileTurning)
/** A strip that lies there, or nothing when none of its pictures ever came. */
export const isStrip = version => tried(version).length > 0 && !isWall(version) && !isBatch(version) && (isUnderWay(version) || tried(version).some(piece => piece.file))
export const strip = version => hang(door, version)

const ROOM = 190, body = document.body, table = $('table'), work = $('work')
/** The picture before lies whole below the sheet with the words where that leaves room, else as a strip under the new one. Settled when the sheet opens, with the window, and with the number of rulers. */
let settled = {}
/** Two pictures of this card lie on the sheet, or will as soon as the one under way has come. A word about one that did not come needs the place too. */
const areTwo = () => isBroken(top()) || (isUnderWay(top()) ? desk.sheet.versions.some(canCompare) : Boolean(before()))
function lies(whole) {
  body.classList.toggle('paired', whole)
  body.classList.toggle('only-one', Boolean(desk.turning) && !whole && !areTwo())
  compared.classList.toggle('knob-whole', whole)
  const strip = !whole && desk.turning && document.querySelector('.picture > .under')
  if (strip && compared.parentElement !== strip) strip.append(compared)
}
view(() => {
  if (!desk.turning || body.classList.contains('tooled') || top() && isStrip(top()) || !areTwo()) return lies(false)
  const key = [innerWidth, innerHeight, rulers.querySelectorAll('.knob').length, body.classList.contains('flat'), Boolean(top()?.picture)].join()
  lies(key === settled.key ? settled.is : body.classList.contains('paired'))
  if (key === settled.key) return
  setTimeout(() => {
    const [room, sheet, picture] = [table, work, document.querySelector('.picture') ?? work].map(place => place.getBoundingClientRect())
    // in a narrow pane there is room below the picture, elsewhere below the words
    settled = { key, is: sheet.height > 0 && sheet.top < room.top + 8 && Boolean(top()?.picture) && room.bottom - (innerWidth > 680 && !body.classList.contains('flat') ? sheet : picture).bottom > ROOM }
    show()
  })
})
addEventListener('resize', () => desk.turning && show())
