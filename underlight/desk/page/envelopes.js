import { $, fill, h, settle } from './dom.js'
import { say, size, spoken } from './server.js'
import { desk, show, top, view } from './state.js'
import { arrow, icon } from './icons.js'
import { accept, comesFirst, hold, putDown, take } from './taking.js'
import { putAway, toolOn } from './hand.js'
import { heap } from './sheets.js'

const SIGNS = { draw: 'pen', line: 'pen', colour: 'circle', change: 'circle', move: 'play', solid: 'solid', use: 'save' }
const NAMES = ['draw', 'line', 'colour', 'change', 'move', 'solid', 'use']
const bags = $('bags'), spread = $('spread')
const narrow = matchMedia('(max-width: 560px)')
narrow.addEventListener('change', show)
/** Where two sheets lie over the envelopes, the pictures need the height more than what looks out of those. `batch.css` asks the same. */
const short = matchMedia('(max-height: 940px)')
short.addEventListener('change', show)
const stillness = matchMedia('(prefers-reduced-motion: reduce)')

const ON_FRONT = 6
/** The front has room for so many names. Whoever made many cards of their own finds the rest inside. */
const onFront = cards => cards.length <= ON_FRONT ? cards : [...cards].sort((one, other) => Boolean(one.own) - Boolean(other.own)).slice(0, Math.max(ON_FRONT, cards.filter(card => !card.own).length))

export const envelopes = () => NAMES.map(id => ({ id, name: say(`desk.envelope.${id}`), cards: desk.cards.filter(card => card.envelope === id).sort((one, other) => one.place - other.place) })).filter(({ cards }) => cards.length)

/** What takes the whole table goes when an envelope opens over it. What was begun with it waits. */
const WHOLE_TABLE = ['savingOn', 'lettersOn']

export const openEnvelope = id => settle(() => { if (WHOLE_TABLE.includes(toolOn())) putAway(); Object.assign(desk, { open: desk.open === id ? '' : id, turning: false, connecting: false, menu: '' }); show(); return Promise.resolve() })

const nameOn = card => card.id === 'own' && narrow.matches ? say('desk.title.snap') : card.name

/** The width of words in letters of a square script. */
const long = words => [...words].reduce((sum, letter) => sum + (letter.charCodeAt(0) > 0x2E7F ? 1 : .53), 0)

/** A bag is what looks out of it and its front; the space to the next row follows. */
const tracks = rows => `${Array(rows).fill('minmax(10px, 1fr) auto').join(' var(--between) ')} 0px`

function measure(lying, places) {
  const names = lying.map(({ cards }) => onFront(cards).reduce((sum, card) => sum + long(card.name) + .6, 0))
  const longest = lying.map(({ name, cards }) => Math.max(long(name) * 1.5, ...onFront(cards).map(card => long(nameOn(card)))))
  const cells = desk.sheet ? lying.length : places, rows = Math.ceil(cells / 3), spare = [...names.keys()].sort((one, other) => names[other] - names[one]).slice(0, rows * 3 - cells)
  const across = places > 4 ? Math.ceil(places / 2) : places
  return {
    '--cols-pane': names.map((sum, place) => `${Math.max(sum / 3.3, longest[place]).toFixed(2)}fr`).join(' '),
    '--cols': names.map((sum, place) => `${Math.max(.3 + .022 * sum + .045 * (lying[place].cards.length > 2 ? sum * .55 : sum), longest[place] * .15, .8).toFixed(2)}fr`).join(' '),
    '--tabs': lying.map(({ name }) => `${(long(name) + .8).toFixed(2)}fr`).join(' '),
    '--across': across, '--down': tracks(Math.ceil(places / across)), '--thirds': tracks(rows), spare
  }
}

const shown = (card, which = 'to') => card?.pictures?.[which]

function peek(envelope) {
  const plain = () => h('i', { class: 'face' }, icon(SIGNS[envelope.id]))
  const picture = (card, place) => shown(card) && h('img', { class: place, src: shown(card), alt: '', fetchpriority: 'low', onerror: event => event.target.remove() })
  const [first, second] = envelope.cards.filter(card => shown(card))
  if (envelope.id === 'draw') return [picture(first, 'back') || h('i', { class: 'back' }), h('img', { class: 'face', src: '/underlight/page/draw.webp', alt: '', fetchpriority: 'low' })]
  return [picture(second, 'back') || h('i', { class: 'back' }), picture(first, 'face') || plain()]
}

view(() => {
  bags.hidden = desk.firstStart || !desk.opened
  if (bags.hidden) return
  const lying = envelopes(), leaf = desk.cards.some(card => card.id === 'own')
  const { spare, ...measures } = measure(lying, lying.length + Number(leaf))
  for (const [name, value] of Object.entries(measures)) bags.style.setProperty(name, value)
  document.body.classList.toggle('calm', !desk.sheet && !desk.open && !desk.turning && !document.body.matches('.tooled, .batch, .feeding'))
  document.body.classList.toggle('slim', document.body.matches('.low, .dials, .circling, .tooled, .taken:not(.rest), .feeding:not(.blank-room)') || document.body.classList.contains('batch') && short.matches)
  document.body.classList.toggle('opened', Boolean(desk.open))
  document.body.classList.toggle('held', Boolean(narrow.matches && (desk.hand && top() || document.body.classList.contains('circling')) || desk.open || desk.turning || desk.connecting || document.body.classList.contains('tooled')))
  fill(bags, [spoken(), desk.open, Boolean(desk.sheet), narrow.matches, spare, lying.map(({ cards }) => cards.map(card => [card.id, card.name, card.pictures]))], () => [
    ...lying.map((envelope, place) => h('div', { class: `bag ${envelope.id} ${desk.open === envelope.id ? 'open' : ''} ${spare.includes(place) ? 'wide' : ''}`, role: 'group', 'aria-label': envelope.name },
      h('span', { class: 'peek', 'aria-hidden': 'true' }, ...peek(envelope)),
      h('span', { class: 'front' }, h('b', { 'aria-hidden': 'true' }, envelope.name), h('span', { class: 'names' }, ...onFront(envelope.cards).map(card => h('button', { type: 'button', class: card.id === 'own' ? 'own' : '', onclick: () => take(card.id) }, nameOn(card))))),
      h('button', { type: 'button', class: 'opener', 'aria-expanded': String(desk.open === envelope.id), 'aria-controls': 'spread', 'aria-label': envelope.name, onclick: () => openEnvelope(envelope.id) }))),
    leaf && !desk.sheet && h('button', { type: 'button', class: 'leaf', onclick: () => take('own') }, icon('image'), h('b', {}, say(narrow.matches ? 'desk.title.snap' : 'desk.title.bring')))
  ])
  lie(lying)
})

function lie(lying) {
  const envelope = lying.find(({ id }) => id === desk.open), mine = desk.open === 'mine', leaf = desk.leaves?.[desk.open]
  spread.hidden = !envelope && !mine && !leaf
  if (spread.hidden) return void fill(spread, '', () => [])
  if (leaf) return leaf(spread)
  const many = envelope?.cards.length ?? 0
  spread.className = many > 4 ? 'many' : ''
  spread.dataset.n = many
  spread.style.setProperty('--n', Math.max(1, Math.min(many, 4)))
  if (mine) return heap(spread)
  fill(spread, [spoken(), envelope.id, envelope.cards, top()?.id, top()?.state, desk.putAway], () => [...envelope.cards.map(laid), desk.workflows?.aside(envelope.id)])
}

export const laid = card => h('button', { type: 'button', class: `card ${shown(card) ? '' : 'bare'} ${desk.fresh === card.id ? 'fresh' : ''}`, 'data-card': card.id, onclick: () => take(card.id) }, card.own && h('i', { class: 'yours-sign' }), pair(card), h('h3', {}, card.name), h('p', {}, card.line), cost(card))

/** A card that fits the words better than what lies there. One touch takes it; the words come along. */
export const offer = (card, words, leads = true) => h('button', { type: 'button', class: leads ? 'card offer' : 'card offer hushed', 'data-lamp': leads && '.8', 'data-card': card.id, onclick: () => accept(card, words()) }, pair(card), h('h3', {}, nameOn(card)), h('p', {}, card.line), cost(card), leads && h('span', { class: 'key' }, say('desk.open_it')))

export function pair(card) {
  const from = shown(card, 'from'), to = !stillness.matches && shown(card, 'moves') || shown(card)
  if (!to) return null
  return h('div', { class: 'pair', 'aria-hidden': 'true' },
    from ? h('img', { src: from, alt: '' }) : card.example ? h('span', { class: 'mini' }, card.example) : h('span'),
    arrow(), h('div', { class: 'out' }, to && h('img', { src: to, alt: '' }), card.envelope === 'move' && to === shown(card) && h('i', { class: 'plays' }, icon('play'))))
}

/** What stands between the person and the result: a step before it, a download, or the seconds it took when it was measured here. */
export function cost(card, model = card.models.find(({ id }) => id === card.model)) {
  const before = comesFirst(card)
  if (before) return h('div', { class: 'cost long' }, say('desk.first_this', { card: before.name }))
  if (model?.fetch) return h('div', { class: 'cost long' }, h('span', { class: 'act' }, icon('save'), say('desk.lacks', { size: size(model.fetch) })))
  if (model?.lacks || !model?.seconds) return null
  return h('div', { class: 'cost' }, model.seconds < 60 ? say('desk.about.seconds', { count: Math.max(1, Math.round(model.seconds)) }) : say('desk.about.minutes', { count: Math.round(model.seconds / 60) }))
}

const root = document.documentElement
new ResizeObserver(() => root.style.setProperty('--spread', `${spread.offsetHeight}px`)).observe(spread)
new ResizeObserver(() => { if (bags.offsetHeight) root.style.setProperty('--bags-now', `${bags.offsetHeight}px`) }).observe(bags)
addEventListener('keydown', event => {
  if (event.key !== 'Escape' || event.defaultPrevented || document.querySelector('dialog[open]')) return
  const last = ['menu', 'open', 'turning', 'connecting', 'hand'].find(name => desk[name])
  if (!last && ['savingOn', 'keepsOn'].includes(toolOn())) return void hold(toolOn(), '')
  if (!last) { desk.refused = desk.sheet ? desk.next : desk.words; return show() }
  if (last === 'hand') putDown()
  desk[last] = typeof desk[last] === 'string' ? '' : false
  desk.letterOut = false
  show()
})
