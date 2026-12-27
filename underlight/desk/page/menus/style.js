import { h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, drawnFromWords, show, top } from '../state.js'
import { set, valueOf } from '../dials.js'
import { door } from '../rulers.js'
import { drawers, titleOf } from '../wearing.js'
import { anyBusy, moveRuler, rulerRow } from '../batch/rows.js'
import { icon } from '../icons.js'
import { act } from '../sign.js'
import { face, inOrder, laid, row } from './row.js'
import { listed, loved } from './server_side.js'

const MANY = 8, PAUSE = 160
const worn = () => valueOf('styles') ?? []
const nice = strength => strength === 1 ? '' : ` ${Math.round(strength * 100) / 100}`
export function name() {
  const [first] = worn()
  return first ? `${titleOf(first.name)}${nice(first.strength)}` : 'LoRA'
}
export const more = () => worn().length > 1 ? [`+${worn().length - 1}`] : []

export function wear(styles, still = false) {
  if (still) return door.turn({ styles }, { still })
  set({ styles })
  // what was put on and taken off again before anything was drawn leaves no trace
  if (!styles.length && !drawnFromWords(top())?.settings.styles?.length) { delete desk.touched.styles; show() }
}

let words = '', soon = 0, order = null
const told = () => listed('style', { worn: worn().map(({ name }) => name), words })
/** Those that go with the model. While somebody searches, those nobody knows anything about are there too. */
const fits = one => one.state === 'fits' && !one.helper || worn().some(({ name }) => name === one.file) || one.state !== 'other' && (Boolean(words) || loved.style.includes(one.file))
const all = () => (told()?.items ?? []).filter(fits)

const MISSING = { low: 0, high: 2, step: .05 }
const knobOf = one => ({ ...MISSING, ...door.knobs()?.knobs?.find(knob => knob.style === one.file), tested: one.strength && !worn().some(({ name }) => name === one.file) ? one.strength : door.knobs()?.knobs?.find(knob => knob.style === one.file)?.tested ?? 1 })
const strengthOf = one => worn().find(({ name }) => name === one.file)?.strength ?? 1
const strong = (one, strength) => worn().map(its => its.name === one.file ? { ...its, strength } : its)
const ruler = one => {
  const knob = knobOf(one)
  return h('div', { class: 'menu-inside' }, rulerRow(`strength:${one.file}`, say('menus.strength'), 'strength', knob, strengthOf(one), strengthOf(one) !== knob.tested, (value, still) => wear(strong(one, value), still), () => wear(strong(one, knob.tested))))
}

const search = h('input', { type: 'search', autocomplete: 'off', spellcheck: false, oninput: () => { clearTimeout(soon); soon = setTimeout(() => { words = search.value.trim(); order = null; show() }, PAUSE) } })
const finds = h('label', { class: 'menu-find' }, icon('search'), search)

/** A LoRA of another family does nothing with the new model, so it does not stay on. */
export function leaveOthers() {
  const list = told()?.items
  const left = list && worn().filter(({ name }) => list.find(one => one.file === name)?.state !== 'other')
  if (left && left.length < worn().length) wear(left)
}

export const menu = {
  wide: 348,
  opens() { order = null; words = search.value = '' },
  key: () => [spoken(), all().map(({ id, name, good_for, face, state }) => [id, name, good_for, face, state]), worn().map(({ name }) => name), loved.style, words, Boolean(told())],
  head() {
    finds.hidden = !words && all().length <= MANY
    search.placeholder = search.ariaLabel = say('menus.find', { count: all().length })
    return finds
  },
  make() {
    const on = worn().map(({ name }) => name), its = inOrder('style', all().map(one => ({ ...one, file: one.file, thing: one.id, id: one.file })), on, order)
    order = its.order
    if (!told()) return h('p', { class: 'menu-none' })
    if (!its.top.length && !its.rest.length) return h('p', { class: 'menu-none' }, say(words ? 'menus.nothing' : 'menus.none', { name: told().hand.name ?? '' }))
    return laid(its, one => {
      const isOn = on.includes(one.file), item = { ...one, id: one.thing }
      return row({ kind: 'style', id: one.file, name: one.name, line: one.good_for ?? '', picture: face(item), on: isOn,
        take: () => wear(isOn ? worn().filter(({ name }) => name !== one.file) : [{ name: one.file, strength: one.strength || 1 }]),
        add: !isOn && on.length > 0 && (() => wear([...worn(), { name: one.file, strength: one.strength || 1 }])),
        inside: isOn && ruler(one) })
    })
  },
  busy: anyBusy,
  after(place) { for (const one of all()) if (worn().some(({ name }) => name === one.file)) { const tested = knobOf(one).tested; moveRuler(place, `strength:${one.file}`, strengthOf(one), tested, strengthOf(one) !== tested) } },
  foot: close => [desk.offers.has('open_drawer') && act('shelves', say('menus.manage.style'), { onclick: () => { close(); drawers('style') } }), told()?.hand.name && h('span', { class: 'menu-only' }, say('menus.only', { name: told().hand.name }))],
  footKey: () => told()?.hand.name
}
