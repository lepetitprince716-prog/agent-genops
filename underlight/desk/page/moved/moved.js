import { h } from '../dom.js'
import { known, say } from '../server.js'
import { desk, nameOf, pictureAt, show, top } from '../state.js'
import { drawWith, putOnTop } from '../actions.js'
import { act } from '../sign.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('moved.css', import.meta.url).href }))

const cardOf = version => desk.cards.find(card => card.id === version.card)
const before = version => desk.sheet.versions.find(other => other.id === version.source && other.picture)

/** What our own check found out about a picture that was drawn over another one. */
const found = version => version?.state === 'done' ? version.pieces?.[0]?.facts?.moved : undefined
export const isOver = version => Boolean(found(version) && before(version))

/** Told by the server in the reader's language, or as it came over the wire. */
const inWords = fact => fact?.text ? say(fact.text, fact) : fact

const seen = new Set()

/** A line that is pulled across `place`. How far it stands is `--at` there, from 0 to 1; a touch sends it to the other side. */
export function line(place) {
  const grip = h('button', { type: 'button', class: 'grip', role: 'slider', 'aria-label': say('moved.before'), 'aria-valuemin': '0', 'aria-valuemax': '100', onkeydown: event => {
    const step = { ArrowLeft: -.05, ArrowDown: -.05, ArrowRight: .05, ArrowUp: .05, Home: -1, End: 1 }[event.key]
    if (step) { event.preventDefault(); to(at + step) }
  } }, h('span', {}, say('moved.before')))
  let at = 0
  const to = share => {
    at = Math.min(Math.max(share, 0), 1)
    place.style.setProperty('--at', at)
    grip.setAttribute('aria-valuenow', Math.round(at * 100))
  }
  grip.onpointerdown = event => {
    event.preventDefault()
    grip.focus({ preventScroll: true })
    grip.setPointerCapture(event.pointerId)
    place.classList.remove('runs')
    const { left, width } = place.getBoundingClientRect(), from = event.clientX, began = at
    let pulled = false
    grip.onpointermove = move => { pulled ||= Math.abs(move.clientX - from) > 3; if (pulled) to(began + (move.clientX - from) / width) }
    grip.onpointerup = grip.onpointercancel = () => { grip.onpointermove = null; if (!pulled) { place.classList.add('glides'); to(at > .5 ? 0 : 1); setTimeout(() => place.classList.remove('glides'), 500) } }
  }
  to(0)
  return grip
}

/** The picture before lies over the new one, up to a line one can pull. The first time the line runs across by itself: what moves under it is what changed. */
export function over(version, picture, width) {
  const old = before(version), place = h('div', { class: 'over' }), grip = line(place)
  const image = h('img', { class: 'old', alt: '', draggable: 'false', src: pictureAt(nameOf(desk.sheet.id, old.id), old.picture, width) })
  place.append(picture, image, grip)
  const key = nameOf(desk.sheet.id, version.id) + version.picture
  if (!seen.has(key)) {
    seen.add(key)
    if (!matchMedia('(prefers-reduced-motion: reduce)').matches) Promise.all([image, picture.querySelector('img') ?? picture].map(one => one.decode?.().catch(() => {}))).then(() => place.classList.add('runs'))
  }
  return place
}

/** Under the picture: what became of the old one, and how much of it may be another. The same drawing is only laid over it anew, so this takes a moment. */
export function told(version) {
  const card = cardOf(version), setting = card?.settings.find(setting => setting.id === 'may_change')
  return h('div', { class: 'what-moved' }, h('p', { role: 'status' }, inWords(found(version))), !setting ? act('undo', say('moved.back'), { onclick: () => putOnTop(version.source) }) : allowed(setting, version.settings.may_change, may => {
    if (may !== version.settings.may_change && version === top()) drawWith(card, { idea: version.idea, settings: { may_change: may } })
  }))
}

const picked = {}
/** What the person chose for a card in the hand, beside its words. */
export const pickedFor = card => picked[card.id] ?? {}
export const pick = (card, name, value) => { picked[card.id] = { ...pickedFor(card), [name]: value }; show() }

/** What there is to know and to choose before anything is drawn with a card: its note, and the choices that are settings of their own. */
export const choicesOf = card => [
  known(`card.${card.id}.note`) && h('p', { class: 'line quiet' }, say(`card.${card.id}.note`)),
  ...card.settings.filter(setting => setting.kind === 'choice' && !setting.stands_for).map(setting =>
    allowed(setting, pickedFor(card)[setting.id] ?? setting.default, id => pick(card, setting.id, id))),
  Object.values(card.takes).includes('example') && example(card)
]

/** A second picture that shows how or who. It lies beside the words until it is taken off or something was drawn with it. */
function example(card) {
  const name = pickedFor(card).example, folder = name?.split('/').slice(0, -1).join('/') ?? ''
  if (name) return h('div', { class: 'acts example' }, h('img', { src: `/view?${new URLSearchParams({ type: 'input', subfolder: folder, filename: name.split('/').at(-1) })}`, alt: say(`card.${card.id}.like`) }), act('back', say('moved.no_example'), { onclick: () => pick(card, 'example', undefined) }))
  return h('div', { class: 'acts example' }, act('image', say(`card.${card.id}.like`), { onclick: () => choose(card) }))
}

function choose(card) {
  const file = h('input', { type: 'file', accept: 'image/*', onchange: async () => {
    const form = new FormData()
    form.append('image', file.files[0])
    form.append('subfolder', 'underlight')
    const answer = await fetch('/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) return
    const { name, subfolder } = await answer.json()
    pick(card, 'example', `${subfolder}/${name}`)
  } })
  file.click()
}

const allowed = (setting, now, choose) => h('div', { class: 'several may', role: 'group', 'aria-label': setting.name }, h('span', { class: 'quiet' }, setting.name),
  ...Object.entries(setting.options).map(([id, words]) => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(id === now), onclick: () => choose(id) }, words)))
