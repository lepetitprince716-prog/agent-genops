import { composes, fill, h } from '../dom.js'
import { ask, say } from '../server.js'
import { sentAhead } from '../soon.js'
import { desk, nameOf, show, top, view } from '../state.js'
import { act as tell } from '../actions.js'
import { act } from '../sign.js'
import { icon } from '../icons.js'
import { spelled } from './spelled.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('cast.css', import.meta.url).href }))

const CARD = 'same_person', MOST = 3
let known = [], names = [], left = null, mine = { out: [] }
const seen = new Map()

const theirCard = () => desk.cards.find(card => card.id === CARD)
/** Whether this card draws somebody again. */
export const drawsAgain = card => Boolean(card) && Object.values(card.takes).includes('cast')

/** Those who are kept on the desk. Their names are wishes for this card, so that a sentence with one of them finds it. */
export async function people() {
  if (!desk.offers.has('list_cast')) return
  const answer = await ask('list_cast', {}, sentAhead('list_cast'))
  if (!answer.ok) return
  known = answer.result.cast
  names = known.map(one => one.name)
  for (const one of seen.values()) if (!one.cut) one.old = true
  show()
}

/** Who is named in these words, in the order they come. */
const named = words => known.map(one => [words.search(spelled(one.name)), one.name]).filter(([at]) => at >= 0).sort(([one], [other]) => one - other).map(([, name]) => name)

const key = member => typeof member === 'string' ? member : member.name || member.picture
const words = () => top() ? desk.next : desk.words
const first = () => {
  const version = top()
  if (!version?.picture) return []
  return version.card === CARD && version.settings.cast?.length ? version.settings.cast.map(key) : [nameOf(desk.sheet.id, version.id)]
}

/** Whoever may come: everybody with a name, and those in this picture, who have none yet. */
const around = () => [...new Set([...known.map(one => one.name), ...mine.out])]

/** Who will be in the picture: whoever was laid down by hand, and whoever is named, but nobody who was sent out. */
export function inIt() {
  const { figures, out } = mine, called = named(words()).filter(name => !out.includes(name))
  return [...new Set([...figures ?? (called.length ? [] : first()), ...called])].filter(one => !out.includes(one)).slice(0, MOST)
}

/** This card, when a sentence with a name in it is all that lies on the table. */
export const called = () => !top() && theirCard() && !desk.card?.page && !Object.values(desk.card?.takes ?? {}).includes('file') && named(desk.words).some(name => !mine.out.includes(name)) ? theirCard() : null
export const settingsOf = card => drawsAgain(card) ? { cast: inIt() } : {}
desk.called = given => {
  if (!called()) return null
  const shape = Object.fromEntries(['width', 'height'].filter(name => name in given.settings).map(name => [name, given.settings[name]]))
  return { ...given, card: CARD, model: '', settings: { ...shape, cast: inIt() } }
}

const lay = (figures, out = mine.out) => { left = null; mine = { figures, out }; show() }
function stepIn(one) {
  const now = inIt()
  if (now.length >= MOST) { left = { says: say('cast.full') }; return show() }
  lay([...now, one], mine.out.filter(other => other !== one))
}
const stepOut = one => lay(inIt().filter(other => other !== one), [...mine.out, one])
/** After a picture was drawn the next one begins with whoever is in it. The cards may be told anew at any time, without the names. */
let last = ''
view(() => {
  const card = theirCard(), now = top() ? nameOf(desk.sheet.id, top().id) : ''
  if (card && card.wishes?.names !== names) card.wishes = { ...card.wishes, names }
  if (now !== last) { last = now; left = null; mine = { out: [] } }
})

/** How they look. Asked for once, and again when there is a better cut-out. */
function figureOf(one) {
  const on = known.find(other => other.name === one)
  if (on) return on
  const its = seen.get(one)
  if (!its || its.old) {
    seen.set(one, { ...its, old: false })
    ask('who_is_this', { who: [one.replace(/^(\w{4}\/v\d+).*/, '$1')] }).then(({ ok, result }) => { seen.set(one, ok ? result.cast[0] : { gone: true }); show() })
  }
  return its ?? {}
}

async function name(one, field) {
  const given = field.value.trim(), its = known.find(other => other.name === one)
  if (!given && its) {
    if (!await tell('forget_person', { name: one })) return
    lay(inIt().filter(other => other !== one))
    left = { back: its }
    return people()
  }
  if (!given || given === its?.name) return void (field.value = its?.name ?? '')
  const kept = await tell('keep_person', its ? { name: given, was: one } : { name: given, picture: one })
  if (!kept) return
  const now = inIt()
  lay((now.includes(one) ? now : [...now, one]).map(other => other === one ? kept.person.name : other))
  left = { says: say('cast.kept', { name: kept.person.name }) }
  await people()
}

const upload = () => {
  const file = h('input', { type: 'file', accept: 'image/*', onchange: async () => {
    const form = new FormData()
    form.append('image', file.files[0])
    form.append('subfolder', 'underlight')
    const answer = await fetch('/api/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) return
    const its = await answer.json()
    stepIn(`${its.subfolder}/${its.name}`)
  } })
  file.click()
}

function standing(one, inside) {
  const its = figureOf(one), on = known.some(other => other.name === one), called = on ? one : say('cast.someone')
  const field = inside && h('input', { type: 'text', class: `name ${on ? '' : 'empty'}`, maxLength: 24, value: on ? one : '', placeholder: say('cast.name'), 'aria-label': `${say('cast.name')}, ${called}`, autocomplete: 'off', spellcheck: false,
    onchange: event => name(one, event.target), onkeydown: event => { if (event.key === 'Enter' && !composes(event)) { event.preventDefault(); event.target.blur() } } })
  return h('div', { class: `figure ${inside ? 'comes' : 'stays'} ${its.cut ? 'cut' : ''}` },
    h('label', { class: `body ${mine.figures ? 'yours' : ''}` }, h('input', { type: 'checkbox', checked: inside, 'aria-label': say(inside ? 'cast.step_out' : 'cast.step_in', { name: called }), onchange: () => inside ? stepOut(one) : stepIn(one) }), its.figure ? h('img', { src: its.figure, alt: '', draggable: 'false' }) : h('i', { class: 'nobody' }, its.gone && icon('image'))),
    field || h('span', { class: 'name' }, on ? one : ''))
}

const row = h('div', { class: 'cast' })
/** Those who come stand in front, the others wait beside them. */
export function castOf() {
  const now = inIt(), waiting = around().filter(one => !now.includes(one)), looks = [...now, ...waiting].map(one => figureOf(one))
  fill(row, [now, waiting, Boolean(mine.figures), looks, left?.says, left?.back?.name, document.documentElement.lang], () => [
    h('div', { class: 'stand' }, ...now.map(one => standing(one, true)), now.length < MOST && h('button', { type: 'button', class: 'more', onclick: () => upload() }, icon('image'), h('span', {}, say('cast.more')))),
    waiting.length > 0 && h('div', { class: 'others' }, ...waiting.map(one => standing(one, false))),
    left && h('div', { class: 'cast-left', role: 'status' }, left.back ? act('undo', say('cast.back', left.back), { onclick: async () => { const { back } = left; left = null; if (await tell('keep_person', { name: back.name, picture: back.picture, signs: back.signs })) people() } }) : h('p', {}, left.says))
  ])
  return row
}

/** Under a finished picture: whether they are still themselves, as far as colours tell. */
export const isStill = version => Boolean(version?.state === 'done' && version.pieces?.[0]?.facts?.gone)
export function still(version) {
  const { kept, gone } = version.pieces[0].facts
  return h('div', { class: 'what-moved still' }, h('p', { role: 'status' }, kept.text ? say(kept.text) : kept, ...Object.entries(gone).map(([who, colours]) => h('span', { class: 'lost' }, Object.keys(gone).length > 1 && !/^\d$/.test(who) && h('b', {}, who), ...colours.map(colour => h('i', { style: `background:${colour}`, title: colour }))))))
}
