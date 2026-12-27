import { h } from '../dom.js'
import { known, say } from '../server.js'
import { desk, nameOf, onlyWords, pictureAt, show, top } from '../state.js'
import { drawWith, putOnTop } from '../actions.js'
import { choice } from '../tool/tool.js'
import { act } from '../sign.js'
import { icon } from '../icons.js'
import { best } from '../wish.js'
import { accept, takes } from '../taking.js'
import { castOf, drawsAgain } from '../cast/cast.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('moved.css', import.meta.url).href }))

const cardOf = version => desk.cards.find(card => card.id === version.card)
const before = version => desk.sheet.versions.find(other => other.id === version.source && other.picture)

/** What our own check found out about a picture that was drawn over another one. */
const found = version => version?.state === 'done' ? version.pieces?.[0]?.facts?.moved : undefined
export const isOver = version => Boolean(found(version) && before(version))

/** Told by the server in the reader's language, or as it came over the wire. */
const inWords = fact => fact?.text ? say(fact.text, fact) : fact

const seen = new Set()

/** A line that is pulled across `place`. How far it stands is `--at` there, from 0 to 1; a touch sends it to the other side. With `anywhere` the whole place pulls it. */
export function line(place, { anywhere = false } = {}) {
  const grip = h('button', { type: 'button', class: 'grip', role: 'slider', 'aria-label': say('moved.before'), 'aria-valuemin': '0', 'aria-valuemax': '100', onkeydown: event => {
    const step = { ArrowLeft: -.05, ArrowDown: -.05, ArrowRight: .05, ArrowUp: .05, Home: -1, End: 1 }[event.key]
    if (step) { event.preventDefault(); to(at + step) }
  } }, h('span', {}, icon('pull'), say('moved.before')))
  let at = 0
  const to = share => {
    at = Math.min(Math.max(share, 0), 1)
    place.style.setProperty('--at', at)
    grip.setAttribute('aria-valuenow', Math.round(at * 100))
  }
  grip.onpointerdown = event => {
    event.preventDefault()
    grip.focus({ preventScroll: true, focusVisible: false })
    grip.setPointerCapture(event.pointerId)
    place.classList.remove('runs')
    const { left, width } = place.getBoundingClientRect(), from = event.clientX, began = at
    let pulled = false
    grip.onpointermove = move => { pulled ||= Math.abs(move.clientX - from) > 3; if (pulled) to(began + (move.clientX - from) / width) }
    grip.onpointerup = grip.onpointercancel = () => { grip.onpointermove = null; if (!pulled) { place.classList.add('glides'); to(at > .5 ? 0 : 1); setTimeout(() => place.classList.remove('glides'), 500) } }
  }
  if (anywhere) {
    let pulled = false
    place.addEventListener('pointerdown', event => {
      pulled = false
      if (event.button || grip.contains(event.target)) return
      const from = event.clientX, follow = move => {
        if (!pulled && Math.abs(move.clientX - from) < 5) return
        if (!pulled) { pulled = true; place.setPointerCapture(event.pointerId); place.classList.remove('runs') }
        const { left, width } = place.getBoundingClientRect()
        to((move.clientX - left) / width)
      }
      const end = () => { place.removeEventListener('pointermove', follow); place.removeEventListener('pointerup', end); place.removeEventListener('pointercancel', end) }
      place.addEventListener('pointermove', follow)
      place.addEventListener('pointerup', end)
      place.addEventListener('pointercancel', end)
    })
    // letting go is no click on the picture below
    place.addEventListener('click', event => { if (pulled) { pulled = false; event.preventDefault(); event.stopPropagation() } }, true)
    place.addEventListener('dragstart', event => event.preventDefault())
  }
  to(0)
  return grip
}

/** The picture before lies over the new one, up to a line one can pull. The first time the line runs across by itself: what moves under it is what changed. */
export function over(version, picture, width) {
  const old = before(version), place = h('div', { class: 'over' }), grip = line(place, { anywhere: true })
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
  return h('div', { class: 'what-moved' }, h('p', { role: 'status' }, inWords(found(version))), setting && allowed(setting, version.settings.may_change, may => {
    if (may !== version.settings.may_change && version === top()) drawWith(card, { idea: version.idea, settings: { may_change: may } })
  }, false, version.touched?.includes('may_change')), act('undo', say('moved.back'), { onclick: () => putOnTop(version.source) }))
}

const picked = {}
/** What the person chose for a card in the hand, beside its words. */
export const pickedFor = card => picked[card.id] ?? {}
export const pick = (card, name, value) => { picked[card.id] = { ...pickedFor(card), [name]: value }; show() }

/** Somebody writes under this card what another one does better. */
export const elsewhere = card => { const other = known(`card.${card.id}.note`) && best(desk.next, desk.cards); return other && other !== card && !onlyWords(other) && !takes(other, 'file') ? other : null }

const otherwise = (card, other) => other && h('div', { class: 'acts elsewhere' }, h('span', { class: 'quiet' }, say(`card.${card.id}.note`)), act('circle', other.name, { onclick: () => accept(other, desk.next.trim()) }))

/** What there is to choose before anything is drawn with a card. How much may change is chosen when one sees it, under the picture. */
export const choicesOf = card => [
  drawsAgain(card) && castOf(),
  otherwise(card, elsewhere(card)),
  ...card.settings.filter(setting => setting.kind === 'choice' && !setting.stands_for && setting.id !== 'may_change').map(setting =>
    allowed(setting, pickedFor(card)[setting.id] ?? setting.default, id => pick(card, setting.id, id), true, setting.id in pickedFor(card))),
  Object.values(card.takes).includes('example') && example(card)
]

/** A second picture that shows how or who. It lies beside the words until it is taken off or something was drawn with it. */
function example(card) {
  const name = pickedFor(card).example, folder = name?.split('/').slice(0, -1).join('/') ?? ''
  if (name) return h('div', { class: 'acts example' }, h('img', { src: `/api/view?${new URLSearchParams({ type: 'input', subfolder: folder, filename: name.split('/').at(-1) })}`, alt: say(`card.${card.id}.like`) }), act('back', say('moved.no_example'), { onclick: () => pick(card, 'example', undefined) }))
  return h('div', { class: 'acts example' }, act('image', say(`card.${card.id}.like`), { onclick: () => choose(card) }))
}

function choose(card) {
  const file = h('input', { type: 'file', accept: 'image/*', onchange: async () => {
    const form = new FormData()
    form.append('image', file.files[0])
    form.append('subfolder', 'underlight')
    const answer = await fetch('/api/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) return
    const { name, subfolder } = await answer.json()
    pick(card, 'example', `${subfolder}/${name}`)
  } })
  file.click()
}

const allowed = (setting, now, choose, named = true, yours = false) => h('div', { class: 'several may', role: 'group', 'aria-label': setting.name }, named && h('span', { class: 'quiet' }, setting.name),
  ...Object.entries(setting.options).map(([id, words]) => choice(words, { chosen: id === now, yours, onclick: () => choose(id) })))
