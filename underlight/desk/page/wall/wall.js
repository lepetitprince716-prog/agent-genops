import { h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, isWall, nameOf, pictureAt, show, top, view } from '../state.js'
import { act as ask, copyLetter, putOnTop, sendOrKeep } from '../actions.js'
import { valueOf } from '../dials.js'
import { act } from '../sign.js'
import { HERE } from '../english.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('wall.css', import.meta.url).href }))

const MOST = 3, GAP = 8, EDGE = 14, LARGEST = 576
/** The least width its words and its button need. */
const WORDS = 236
/** A finger needs a larger frame than a pointer. */
const smallest = width => width < 560 ? 74 : 56
const word = (key, facts) => say(`card.draft_wall.${key}`, facts)
const isGoing = version => ['waiting', 'drawing'].includes(version.state)
/** The circles stay with their wall while the page is open. */
const circles = new Map()
const circled = () => circles.get(place(top())) ?? []
const place = version => nameOf(desk.sheet.id, version.id)

let shown = null

/** A contact sheet on the light table. The frame one points at keeps its light, the others give theirs up, and it lies large on the far side. */
export function wallOf(version) {
  const name = place(version)
  const frames = version.pieces.map((_, at) => h('button', { type: 'button', class: 'draft', tabindex: at ? '-1' : '0', onpointerenter: event => event.pointerType === 'mouse' && look(at), onfocus: event => event.target.matches(':focus-visible') && look(at), onclick: () => take(at) }, h('span', { class: 'film' }), h('b', {}, String(at + 1))))
  const grid = h('div', { class: 'frames', role: 'group', 'aria-label': version.idea, onkeydown: walk, onpointerleave: () => shown.taken || look(-1) }, ...frames)
  const loupe = h('div', { class: 'loupe', hidden: true })
  const come = h('span', { class: 'quiet', role: 'status' }), left = h('span', { class: 'quiet left' })
  const run = h('div', { class: 'run', 'data-pen': 'run', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') })
  const room = h('div', { class: 'room' }, grid, loupe)
  const sheet = h('section', { class: 'sheet picture wall', onclick: event => event.target.closest('.draft, .loupe') || let_go() }, h('div', { class: 'paper' }), h('div', { class: 'head' }, come, likeWhich(version), left), room, run)
  shown = { name, frames, grid, room, loupe, come, left, run, sheet, at: -1, taken: false, columns: 0, ratio: version.width ? version.width / version.height : valueOf('width') / valueOf('height') || 1 }
  sheet.style.setProperty('--shape', shown.ratio)
  measured.disconnect()
  measured.observe(room)
  develop(version)
  return sheet
}

/** Which drafts this wall began from. A touch lays the wall they are on back on the table. */
export const numbersOf = begins => begins.numbers.join(/^(zh|ja)/.test(spoken()) ? '、' : ', ')
function likeWhich({ settings: { begins } }) {
  if (!begins) return null
  const seen = begins.numbers.map((number, place) => h('img', { src: `${pictureAt(nameOf(desk.sheet.id, begins.version), begins.files[place].replace(/ \[output\]$/, ''), 160)}&number=${number}`, alt: '' }))
  return h('button', { type: 'button', class: 'act came-from', onclick: () => putOnTop(begins.version) }, ...seen, h('span', {}, word('like', { numbers: numbersOf(begins) })))
}

const measured = new ResizeObserver(() => shown && spread())

/** As many columns as leave the pictures largest. When they would get too small to tell apart, the sheet is longer than the table instead. */
function spread() {
  const { room, grid, lying: count, ratio } = shown, width = room.clientWidth, height = room.clientHeight, under = 20
  if (!width) return
  const sizes = Array.from({ length: count }, (_, at) => at + 1).map(columns => ({ columns, wide: Math.min((width - GAP * (columns + 1)) / columns, ((height - 14) / Math.ceil(count / columns) - GAP - under) * ratio) }))
  let best = sizes.reduce((one, other) => other.wide > one.wide ? other : one)
  if (best.wide < smallest(width)) {
    const columns = Math.max(3, Math.floor((width - GAP) / (smallest(width) + GAP)))
    best = { columns, wide: (width - GAP * (columns + 1)) / columns }
  }
  shown.columns = best.columns
  grid.style.setProperty('--columns', best.columns)
  grid.style.setProperty('--wide', `${Math.floor(best.wide)}px`)
  if (shown.at >= 0) lay(shown.at)
}

/** Each picture shows itself when it is there. */
function develop(version) {
  const { frames, name, come, left, run, sheet } = shown, going = isGoing(version), mine = circled()
  const there = version.pieces.filter(piece => piece.file).length
  version.pieces.forEach((piece, at) => {
    const frame = frames[at], film = frame.firstElementChild, has = Boolean(piece.file)
    frame.hidden = !has && !going
    frame.disabled = !has
    frame.setAttribute('aria-label', `${word('number', { number: at + 1 })}. ${piece.facts.prompt ?? ''}`)
    frame.setAttribute('aria-pressed', String(mine.includes(at)))
    if (has && film.dataset.file !== piece.file) {
      film.dataset.file = piece.file
      film.replaceChildren(h('img', { src: `${pictureAt(name, piece.file, 320)}&number=${at + 1}`, alt: '', draggable: 'false', onload: event => event.target.classList.add('there') }))
    }
    const ring = frame.querySelector('.ring')
    if (mine.includes(at) && !ring) frame.append(h('i', { class: 'ring', 'data-pen': 'ring' }))
    if (!mine.includes(at)) ring?.remove()
  })
  come.textContent = going ? word('coming', { done: there, count: version.pieces.length }) : word('point')
  left.hidden = run.hidden = !going
  sheet.classList.toggle('developing', going)
  const lying = frames.filter(frame => !frame.hidden).length
  if (lying !== shown.lying) shown.lying = lying, spread()
}

function look(at) {
  if (at === shown.at || at >= 0 && shown.frames[at].disabled) return
  if (shown.taken) let_go()
  shown.at = at
  shown.frames.forEach((frame, other) => { frame.classList.toggle('on', other === at); if (at >= 0) frame.tabIndex = other === at ? 0 : -1 })
  shown.sheet.classList.toggle('looking', at >= 0)
  if (at >= 0) lay(at)
  else shown.loupe.hidden = true
}

/** The large one lies where the frame is not, so it never covers what the hand is moving over. Its words stand under it, or beside it where the sheet is low. Once it is taken it may cover the frame. */
function lay(at) {
  const { loupe, room, frames, name, ratio, taken } = shown, piece = top().pieces[at], frame = frames[at], hadFocus = loupe.contains(document.activeElement)
  const wide = room.clientWidth, high = room.clientHeight, narrow = wide < 560
  const before = frame.offsetLeft, after = wide - before - frame.offsetWidth, upper = frame.offsetTop - room.scrollTop + frame.offsetHeight / 2 < high / 2
  const free = (narrow ? wide : Math.max(before, after)) - 2 * EDGE, tall = (narrow ? high * (taken ? .8 : .5) : high) - 2 * EDGE
  const over = Math.min(free, (tall - (taken ? 180 : 110)) * ratio, LARGEST), lying = narrow ? taken : over < WORDS
  const across = lying ? Math.min((taken ? wide - 2 * EDGE : free) - (taken ? WORDS - 50 * narrow : 170), tall * ratio, LARGEST) : narrow ? Math.min(free, tall * ratio) : over
  const mine = circled().includes(at), full = !mine && circled().length >= MOST
  loupe.className = `loupe ${narrow ? upper ? 'to-bottom' : 'to-top' : before < after ? 'right' : 'left'} ${lying ? 'lying' : ''} ${taken ? 'taken' : ''}`
  loupe.style.setProperty('--across', `${Math.floor(across)}px`)
  loupe.style.setProperty('--from', `${room.scrollTop}px`)
  loupe.style.setProperty('--high', `${high}px`)
  loupe.replaceChildren(
    h('img', { src: `${pictureAt(name, piece.file, 640)}&number=${at + 1}`, alt: piece.facts.prompt ?? '' }),
    h('div', { class: 'about' },
      h('p', { class: 'prompted', lang: 'en' }, h('b', {}, `${at + 1} `), piece.facts.prompt ?? ''),
      taken && h('div', { class: 'choices' },
        h('button', { type: 'button', class: 'key', onclick: () => large(at) }, word('large')),
        act('circle', word(full ? 'enough' : mine ? 'uncircle' : 'circle'), { onclick: () => full || circle(at), disabled: full })),
      taken && h('p', { class: 'quiet' }, word('large.how'))))
  loupe.hidden = false
  if (hadFocus) loupe.querySelector('.key')?.focus({ preventScroll: true })
}

function take(at) {
  const again = shown.taken && shown.at === at
  shown.at = -1
  shown.taken = false
  look(at)
  if (again) return
  shown.taken = true
  if (desk.open) { desk.open = ''; show() }
  lay(at)
  shown.loupe.querySelector('.key').focus({ preventScroll: true })
}

function let_go() {
  if (!shown?.taken) return false
  const at = shown.at
  shown.taken = false
  look(-1)
  shown.frames[at].tabIndex = 0
  return true
}

function walk(event) {
  const at = shown.frames.indexOf(document.activeElement), step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: shown.columns, ArrowUp: -shown.columns }[event.key]
  if (at < 0 || !step || !shown.frames[at + step] || shown.frames[at + step].disabled) return
  event.preventDefault()
  shown.frames[at + step].focus()
  look(at + step)
}

addEventListener('keydown', event => {
  if (event.key !== 'Escape' || !shown?.sheet.isConnected || !shown.taken) return
  event.preventDefault()
  const at = shown.at
  let_go()
  shown.frames[at].focus({ preventScroll: true })
}, true)

function circle(at) {
  const mine = circled()
  circles.set(shown.name, mine.includes(at) ? mine.filter(one => one !== at) : [...mine, at].sort((one, other) => one - other))
  let_go()
  show()
}

function large(at) {
  desk.unsent = false
  return ask('pick_one', { sheet: desk.sheet.id, version: top().id, number: at + 1 })
}

/** What the one button does while a wall lies there. */
export function wallPress() {
  const mine = circled()
  if (mine.length) return { says: mine.length > 1 ? word('more', { count: mine.length }) : word('more.one'), go: () => sendOrKeep('draw', { idea: top().idea, card: top().card, model: top().choice, sheet: desk.sheet.id, settings: { like: mine.map(at => at + 1) } }) }
  return { says: word('again', { count: valueOf('count') }), again: ['done', 'stopped'].includes(top().state) }
}

/** Nobody wrote these pictures one by one: that is said, with the way to better ones. */
export const fromOneLine = version => isWall(version) && ['', HERE].includes(version.written_by) && !version.settings.begins && new Set(version.pieces.map(piece => piece.facts.prompt)).size === 1

export const toMyAi = () => h('div', { class: 'wall-note' }, h('p', { class: 'quiet' }, word('same_words')), h('button', { type: 'button', class: 'key low', onclick: () => copyLetter() }, say('desk.copy')))

/** How many, on the empty sheet of this card. */
export function howMany(set) {
  const its = desk.card?.gives === 'drafts' && desk.card.settings.find(setting => setting.id === 'count')
  if (!its) return null
  return h('div', { class: 'several many', role: 'radiogroup', 'aria-label': its.name }, ...[16, 32].map(count => h('label', { class: 'opt', 'data-pen': 'ring' }, h('input', { type: 'radio', name: 'count', checked: valueOf('count') === count, onchange: () => set({ count }) }), h('span', {}, word('pictures', { count })))))
}

view(() => {
  const version = top()
  if (!shown || !isWall(version) || shown.name !== place(version)) return
  develop(version)
})
