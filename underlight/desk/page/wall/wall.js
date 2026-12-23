import { fill, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, isWall, nameOf, pictureAt, show, top, view } from '../state.js'
import { putOnTop } from '../actions.js'
import { valueOf } from '../dials.js'
import { act } from '../sign.js'
import { draftAt, go, isGoing, modeOf, startOver, wallNow, word } from './place.js'
import { keep, ratingOf, unkeep } from './rating.js'
import { group, isGone } from './rounds.js'
import { large } from './large.js'
import { marks, partsOf } from './marks.js'
import { fourOf } from './four.js'
import { sizeOf } from '/underlight/fonts/type.js'
import { endOf, nextWall, nextWallSays } from './end.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('wall.css', import.meta.url).href }))

const GAP = 8, EDGE = 14, LARGEST = 576, FOUR = 4
/** The least width its words and its button need. */
const WORDS = 236
/** A finger needs a larger frame than a pointer. */
const smallest = width => width < 560 ? 74 : 56
const place = version => nameOf(desk.sheet.id, version.id)

let shown = null

export const wallOf = version => ({ four: fourOf, end: endOf })[modeOf(version)]?.(version) ?? sheetOf(version)

/** A contact sheet on the light table. The frame one points at keeps its light, the others give theirs up, and it lies large on the far side. */
function sheetOf(version) {
  const name = place(version)
  const frames = version.pieces.map((_, at) => h('button', { type: 'button', class: 'draft', tabindex: at ? '-1' : '0', onpointerenter: event => event.pointerType === 'mouse' && look(at), onfocus: event => event.target.matches(':focus-visible') && look(at), onclick: () => take(at) }, h('span', { class: 'film' }), h('b', {}, String(at + 1))))
  const grid = h('div', { class: 'frames', role: 'group', 'aria-label': version.idea, onkeydown: walk, onpointerleave: () => shown.taken || look(-1) }, ...frames)
  const loupe = h('div', { class: 'loupe', hidden: true })
  const come = h('span', { class: 'quiet', role: 'status' }), left = h('span', { class: 'quiet left' }), ways = h('div', { class: 'acts' })
  const run = h('div', { class: 'run', 'data-pen': 'run', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') })
  const room = h('div', { class: 'room' }, grid, loupe)
  const sheet = h('section', { class: 'sheet picture wall', onclick: event => event.target.closest('.draft, .loupe') || let_go() }, h('div', { class: 'paper' }), h('div', { class: 'head' }, come, likeWhich(version), left, ways), room, run)
  shown = { name, frames, grid, room, loupe, come, left, ways, run, sheet, at: -1, taken: false, columns: 0, ratio: version.width ? version.width / version.height : valueOf('width') / valueOf('height') || 1 }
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
  if (shown.at >= 0) seat(shown.at)
}

/** Each picture shows itself when it is there. */
function develop(version) {
  const { frames, name, come, left, ways, run, sheet } = shown, going = isGoing(version), wall = wallNow(version), mine = wall.rating.kept
  const there = version.pieces.filter(piece => piece.file).length
  version.pieces.forEach((piece, at) => {
    const frame = frames[at], film = frame.firstElementChild, has = Boolean(piece.file)
    frame.hidden = !has && !going
    frame.disabled = !has
    const said = wall.rating.said.filter(({ number }) => number === at + 1)
    frame.setAttribute('aria-label', [word('number', { number: at + 1 }), ...said.map(({ words }) => words), piece.facts.prompt].filter(Boolean).join('. '))
    frame.classList.toggle('written-on', said.length > 0)
    frame.setAttribute('aria-pressed', String(mine.includes(at + 1)))
    frame.classList.toggle('gone', isGone(wall.rating, at + 1) && !mine.includes(at + 1))
    if (has && film.dataset.file !== piece.file) {
      film.dataset.file = piece.file
      film.replaceChildren(h('img', { src: `${pictureAt(name, piece.file, 320)}&number=${at + 1}`, alt: '', draggable: 'false', onload: event => event.target.classList.add('there') }))
    }
    const ring = frame.querySelector('.ring')
    if (mine.includes(at + 1) && !ring) frame.append(h('i', { class: 'ring', 'data-pen': 'ring' }))
    if (!mine.includes(at + 1)) ring?.remove()
  })
  come.textContent = going ? word('coming', { done: there, count: version.pieces.length }) : mine.length ? word('kept', { count: mine.length }) : wall.rating.passed.length ? word('kept.none') : word('point')
  const open = there >= FOUR && group(wall)?.length !== 0, over = there >= FOUR && !open && !mine.length
  fill(ways, [spoken(), open, over, mine.length > 0], () => [
    mine.length > 0 && act('check', word('kept.see'), { onclick: () => go(top(), 'end') }),
    open && act('quarters', word('four'), { onclick: () => go(top(), 'four') }), over && act('undo', word('anew'), { onclick: () => startOver(top()) })])
  shown.marks?.draw()
  if (shown.taken) sayHold(mine.includes(shown.at + 1))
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

/** The large one with its words. Once it is taken one can say something about it. */
function lay(at) {
  const { loupe, taken } = shown, version = top(), piece = version.pieces[at]
  const parts = partsOf(version, at + 1).filter(Boolean), film = h('div', { class: 'whole-one', style: `background-image:url("${draftAt(version, at + 1, 160)}")` }, h('img', { src: draftAt(version, at + 1, 640), alt: piece.facts.prompt ?? '' })), isKept = () => ratingOf(top()).kept.includes(at + 1)
  shown.marks = taken ? marks(version, at + 1, film) : null
  shown.hold = taken ? act('circle', '', { onclick: () => { (isKept() ? unkeep : keep)(top(), at + 1); let_go() } }) : null
  sayHold(isKept())
  loupe.replaceChildren(film, h('div', { class: 'about' },
    taken ? shown.marks.five : parts.length > 0 && h('p', { class: 'said-of' }, ...parts.map(part => h('span', {}, part))),
    h('p', { class: 'prompted', lang: 'en' }, h('b', {}, `${at + 1}`), piece.facts.prompt ?? ''),
    taken && shown.marks.wrote,
    taken && h('div', { class: 'choices' }, h('button', { type: 'button', class: 'key', onclick: () => large(top(), at + 1) }, word('large')), shown.hold),
    taken && h('p', { class: 'quiet' }, word('large.how'))))
  loupe.hidden = false
  seat(at)
  // its words are broken into lines, and its letters come, a moment later
  document.fonts.ready.then(() => requestAnimationFrame(() => requestAnimationFrame(() => shown?.at === at && film.isConnected && seat(at))))
}

/** It lies where the frame is not, so it never covers what the hand is moving over. Its words stand under it, or beside it where the sheet is low. Once it is taken it may cover the frame. */
function seat(at) {
  const { loupe, room, frames, ratio, taken } = shown, frame = frames[at], wide = room.clientWidth, high = room.clientHeight, narrow = wide < 560
  const before = frame.offsetLeft, after = wide - before - frame.offsetWidth, upper = frame.offsetTop - room.scrollTop + frame.offsetHeight / 2 < high / 2
  loupe.style.setProperty('--from', `${room.scrollTop}px`)
  loupe.style.setProperty('--high', `${high}px`)
  loupe.style.setProperty('--lines', Math.max(1, Math.floor((high - 330) / sizeOf('word')[1])))
  const beside = Math.max(before, after) - 2 * EDGE, free = narrow || taken ? wide - 2 * EDGE : beside, tall = (narrow ? high / 2 : high) - 2 * EDGE
  const about = loupe.lastElementChild, page = about.querySelector('.prompted'), fades = () => page.classList.toggle('longer', page.scrollHeight > page.clientHeight + 2)
  if (narrow && taken) { loupe.className = 'loupe taken over-all'; return fades() }
  const lie = (sideways, across) => {
    loupe.className = `loupe ${narrow ? upper ? 'to-bottom' : 'to-top' : before < after ? 'right' : 'left'} ${sideways ? 'sideways' : ''} ${taken ? 'taken' : ''}`
    loupe.style.setProperty('--across', `${Math.floor(across)}px`)
    page.style.removeProperty('--fits')
    // the page of the book gives way until all below it is seen, and ends between two lines
    const over = Math.max(about.scrollHeight - about.clientHeight, 0), line = sizeOf('word')[1]
    if (over) page.style.setProperty('--fits', Math.max(2, Math.floor((page.clientHeight - over) / line)))
    fades()
  }
  // the words take what they need, the picture what is left
  const most = Math.min(narrow ? free : beside, tall * ratio, LARGEST)
  lie(false, most)
  const under = Math.min(most, (tall - loupe.lastElementChild.offsetHeight) * ratio)
  if (narrow || under >= WORDS) lie(false, narrow ? most : under)
  else lie(true, Math.min(free - (taken ? WORDS : 170), tall * ratio, LARGEST))
  // beside a low picture the draft's own words give way to what one presses
  const about = loupe.lastElementChild
  for (let lines = Number(loupe.style.getPropertyValue('--lines')); lines > 1 && about.scrollHeight > about.clientHeight + 1;) loupe.style.setProperty('--lines', --lines)
  const how = about.querySelector(':scope > .quiet')
  if (how) how.hidden = about.scrollHeight > about.clientHeight + 1
}

const sayHold = kept => { if (shown.hold) shown.hold.lastElementChild.textContent = word(kept ? 'unkeep' : 'keep') }

function take(at) {
  show()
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

/** The number of the draft that lies large, or 0. */
export const takenDraft = () => shown?.sheet.isConnected && shown.taken ? shown.at + 1 : 0

function let_go() {
  if (!shown?.taken) return false
  const at = shown.at
  shown.taken = false
  shown.marks = null
  look(-1)
  show()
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

/** What the one button does while a wall lies there. */
export function wallPress() {
  if (ratingOf(top()).kept.length) return { says: nextWallSays(top()), go: () => nextWall(top()) }
  return { says: word('again', { count: valueOf('count') }), again: ['done', 'stopped'].includes(top().state) }
}

/** How many, on the empty sheet of this card. */
export function howMany(set) {
  const its = desk.card?.gives === 'drafts' && desk.card.settings.find(setting => setting.id === 'count')
  if (!its) return null
  return h('div', { class: 'several many', role: 'radiogroup', 'aria-label': its.name }, ...[16, 32].map(count => h('label', { class: 'opt', 'data-pen': 'ring' }, h('input', { type: 'radio', name: 'count', checked: valueOf('count') === count, onchange: () => set({ count }) }), h('span', {}, word('pictures', { count })))))
}

view(() => {
  const version = top()
  if (!shown?.sheet.isConnected || !isWall(version) || shown.name !== place(version)) return
  develop(version)
})
