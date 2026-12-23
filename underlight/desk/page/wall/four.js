import { h } from '../dom.js'
import { say } from '../server.js'
import { act } from '../sign.js'
import { drawPens } from '../pens.js'
import { desk, isWall, top, view } from '../state.js'
import { bringBack, canStepBack, decide, draftAt, go, modeOf, stepBack, wallNow, word } from './place.js'
import { chosen, group, isGone, isLater, touches } from './rounds.js'
import { partsOf } from './marks.js'

const GAP = 14, LARGEST = 576, MARKED = 150
let shown = null

/** Four drafts as large as the place allows. One touch chooses and the next four lie there. */
export function fourOf(version) {
  const place = h('div', { class: 'quartet', role: 'group', 'aria-label': word('four.ask'), onkeydown: walk })
  const back = act('undo', word('four.back'), { onclick: () => goBack() }), left = h('span', { role: 'status' }), pass = act('close', word('four.none'), { onclick: () => choose(0) }), enough = act('check', word('four.enough'), { onclick: () => go(version, 'end') })
  const sheet = h('section', { class: 'sheet spread fours' }, h('div', { class: 'paper' }), h('div', { class: 'head' }, h('h2', {}, word('four.ask')), h('span', { class: 'quiet left' }), h('div', { class: 'acts' }, act('pictures', word('whole'), { onclick: () => go(version, '') }))),
    place, h('div', { class: 'decides' }, back, left, h('div', {}, pass, enough)), h('div', { class: 'run', 'data-pen': 'run', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') }))
  const strip = h('div', { class: 'whole-wall' }, ...version.pieces.map((_, at) => h('button', { type: 'button', onclick: () => bringBack(version, at + 1) })))
  shown = { id: version.id, sheet, place, strip, back, left, pass, enough, films: new Map(), lying: null, next: null, busy: false, ratio: version.width ? version.width / version.height : 2 / 3 }
  sheet.style.setProperty('--shape', shown.ratio)
  strip.style.setProperty('--shape', shown.ratio)
  measured.disconnect()
  measured.observe(place)
  tell(version)
  return [sheet, strip]
}

const measured = new ResizeObserver(() => fit())

/** Two by two or all in a row, whichever leaves the pictures larger. */
function fit() {
  const { place, ratio } = shown, count = place.childElementCount, wide = place.clientWidth, high = place.clientHeight
  if (!count || !wide) return
  const best = Array.from({ length: count }, (_, at) => at + 1).map(columns => ({ columns, size: Math.min((wide - GAP * (columns - 1)) / columns, (high - GAP * (Math.ceil(count / columns) - 1)) / Math.ceil(count / columns) * ratio, LARGEST) })).reduce((one, other) => other.size > one.size ? other : one)
  shown.columns = best.columns
  place.style.setProperty('--columns', best.columns)
  place.style.setProperty('--wide', `${Math.floor(best.size)}px`)
}

/** The picture itself is kept until it is shown: asked for and unpacked before its turn. */
function film(version, number) {
  if (!shown.films.has(number)) {
    const img = h('img', { src: draftAt(version, number, 640), alt: '', draggable: 'false' })
    img.ready = img.decode().catch(() => {})
    shown.films.set(number, img)
  }
  return shown.films.get(number)
}

/** What will lie there after the next touch, whichever it is. */
function ahead(version) {
  const wall = wallNow(version), { lying } = shown
  const next = group({ ...wall, rating: { ...wall.rating, ...chosen(wall, lying, lying[0]) } }) ?? []
  for (const number of next) film(version, number)
  for (const number of shown.films.keys()) if (![...lying, ...next, ...wall.rating.kept].includes(number)) shown.films.delete(number)
  shown.next = isLater(wall) ? null : next
}

const label = (version, number) => `${word('number', { number })}. ${partsOf(version, number).filter(Boolean).join(', ') || version.pieces[number - 1].facts.prompt || ''}`

function lay(version, lying) {
  const { place } = shown, at = [...place.children].indexOf(document.activeElement), first = document.activeElement === document.body
  shown.lying = lying
  place.replaceChildren(...lying.map(number => h('button', { type: 'button', class: 'pick', 'aria-label': label(version, number), onclick: () => choose(number) }, film(version, number))))
  fit()
  if (at >= 0 || first) place.children[Math.min(Math.max(at, 0), lying.length - 1)]?.focus({ preventScroll: true })
  ahead(version)
}

function tell(version) {
  if (shown.busy) return
  const wall = wallNow(version), { rating } = wall
  if (!shown.lying?.length || shown.lying.some(number => isGone(rating, number))) {
    const planned = shown.next?.length && shown.next.every(number => !isGone(rating, number) && !rating.kept.includes(number)) && !isLater(wall) ? shown.next : group(wall)
    if (planned?.length) lay(version, planned)
    else if (planned) return void queueMicrotask(() => go(version, rating.kept.length ? 'end' : ''))
    else { shown.lying = null; shown.place.replaceChildren(h('p', { class: 'quiet', role: 'status' }, word('four.wait'))) }
  }
  const later = isLater(wall), lies = Boolean(shown.lying)
  shown.sheet.classList.toggle('developing', wall.coming > 0)
  shown.sheet.querySelector('.run').hidden = shown.sheet.querySelector('.left').hidden = !wall.coming
  shown.left.textContent = lies ? word('four.left', { count: touches(wall) }) : ''
  shown.back.disabled = !canStepBack(version)
  shown.pass.hidden = later || !lies
  shown.enough.hidden = !later
  version.pieces.forEach((piece, at) => {
    const chip = shown.strip.children[at], number = at + 1, gone = isGone(rating, number)
    if (piece.file && !chip.childElementCount) chip.append(h('img', { src: draftAt(version, number, 160), alt: '', draggable: 'false' }))
    chip.className = [gone ? 'gone' : rating.kept.includes(number) && 'kept', shown.lying?.includes(number) && 'now'].filter(Boolean).join(' ')
    chip.disabled = !gone
    chip.setAttribute('aria-label', gone ? word('bring_back', { number }) : word('number', { number }))
  })
}

async function choose(number) {
  const version = top(), { lying, place } = shown
  if (shown.busy || !lying) return
  const mine = shown, wall = wallNow(version), given = chosen(wall, lying, number)
  mine.busy = true
  decide(version, given)
  if (number) {
    const its = place.children[lying.indexOf(number)]
    its.append(h('i', { class: 'ring', 'data-pen': 'ring' }))
    its.classList.add('mine')
    place.classList.add('marked')
    drawPens()
    const after = group({ ...wall, rating: { ...wall.rating, ...given } }) ?? []
    await Promise.all([new Promise(done => setTimeout(done, MARKED)), ...after.map(one => film(version, one).ready)])
  }
  mine.busy = false
  place.classList.remove('marked')
  mine.lying = null
  if (shown === mine && top()?.id === mine.id) tell(top())
}

function goBack() {
  if (shown.busy || !canStepBack(top())) return
  shown.lying = shown.next = null
  stepBack(top())
}

function walk(event) {
  const films = [...shown.place.children], at = films.indexOf(document.activeElement), step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: shown.columns, ArrowUp: -shown.columns }[event.key]
  if (!step) return
  event.preventDefault()
  event.stopPropagation()
  films[at + step]?.focus()
}

addEventListener('keydown', event => {
  if (!shown?.sheet.isConnected || event.repeat || event.altKey || event.ctrlKey || event.metaKey || document.querySelector('dialog[open]') || event.target.closest('input, textarea, select')) return
  if (/^[1-4]$/.test(event.key) && shown.lying?.[event.key - 1]) choose(shown.lying[event.key - 1])
  else if (event.key === '0' && !shown.pass.hidden) choose(0)
  else if (event.key === 'Backspace') goBack()
  else if (event.key === 'Escape' && !desk.menu && !desk.connecting) go(top(), '')
  else return
  event.preventDefault()
  event.stopPropagation()
}, true)

view(() => { if (shown?.sheet.isConnected && isWall(top()) && top().id === shown.id && modeOf(top()) === 'four') tell(top()) })
