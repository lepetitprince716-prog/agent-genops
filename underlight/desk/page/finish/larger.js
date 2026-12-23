import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, drawnFromWords, nameOf, pictureAt } from '../state.js'
import { act as ask_for, putOnTop, sendOrKeep } from '../actions.js'
import { act } from '../sign.js'
import { drawPens } from '../pens.js'
import { take } from '../taking.js'
import { begun } from '../begun.js'
import { button, ruler, strengthOf, styled, takes, ways } from './beside.js'

styled()

const DOTS = 300, INCH = 2.54
const SHEETS = { A2: [42, 59.4], A3: [29.7, 42], A4: [21, 29.7], A5: [14.8, 21] }
const NEARLY = .94

/** The largest sheet of paper this many pixels fill at 300 dots per inch, or nearly. */
export function paper(width, height) {
  const short = Math.min(width, height) / DOTS * INCH, long = Math.max(width, height) / DOTS * INCH
  return Object.entries(SHEETS).find(([, [wide, high]]) => short >= wide * NEARLY || long >= high * NEARLY)?.[0] ?? ''
}

/** From this many pixels to that many, and what they are enough for. */
function sizes(from, to, instead) {
  const fills = paper(...to), written = sides => sides.join(' × ')
  return h('p', { class: 'sizes', role: 'status' }, h('span', { class: 'quiet' }, `${written(from)} →`), h('strong', {}, written(to)), h('span', {}, instead || (fills ? say('larger.fills', { paper: fills }) : say('larger.screen'))))
}

/** What enlarging will give, before it is done: the size after it, the sheet it fills, and the time. */
export function largerOver(version, name, width, card, away) {
  const picture = h('div', { class: 'parts' }, h('div', { class: 'head' }, h('button', { type: 'button', class: 'act away', onclick: away }, say('desk.never_mind'))),
    h('div', { class: 'view' }, h('img', { src: pictureAt(name, version.picture, width), alt: version.idea })))
  const beside = h('div', { class: 'choosing' }), setting = card.settings.find(({ id }) => id === 'scale')
  const faces = desk.cards.find(({ takes }) => Object.values(takes).includes('places'))
  const work = begun('largerOn', name + version.picture), keep = () => work.keep({ way, scale, much })
  let known = null, { way = null, scale = null, much = null } = work.had ?? {}

  function draw() {
    keep()
    queueMicrotask(drawPens)
    if (!known) return beside.replaceChildren(h('p', { class: 'line quiet', role: 'status' }, say('parts.looking')))
    const times = scale ?? setting.default, its = taken(), size = [known.width, known.height].map(side => Math.round(side * times)), sharp = strengthOf(card, its)
    const most = Math.sqrt(known.most / known.width / known.height), tooLarge = times > most
    beside.replaceChildren(
      sizes([known.width, known.height], size, tooLarge && say('larger.too_large')),
      ...[known.small_faces > 0 && faces && h('p', { class: 'first-this' }, h('span', {}, say('larger.small_faces', { count: known.small_faces })), h('button', { type: 'button', class: 'act', onclick: () => take(faces.id) }, faces.name)), ways(known.ways, its, id => { way = id; much = null; draw() }), ruler({ ...setting, tested: setting.default }, scale, value => { scale = value; keep() }, draw), sharp && ruler(sharp, much, value => { much = value; keep() }, draw)].filter(Boolean),
      h('div', { class: 'start' }, h('span', { class: 'quiet' }, takes(its, (times / setting.default) ** 2)), button(card.name, start, tooLarge, its)))
  }

  const taken = () => known.ways.find(({ id, stands }) => way ? id === way : stands)
  const start = () => sendOrKeep('draw', { idea: drawnFromWords(version)?.idea || desk.sheet.title, card: card.id, model: taken().id, sheet: desk.sheet.id, settings: { picture: known.version, ...scale !== null && { scale }, ...much !== null && { detail: much } } }, true)

  draw()
  ask('ways_to_enlarge', { sheet: desk.sheet.id, version: version.id }).then(async answer => {
    if (!answer.ok) { await ask_for('ways_to_enlarge', { sheet: desk.sheet.id, version: version.id }); return away() }
    known = answer.result
    aims[nameOf(desk.sheet.id, known.source)] = known.look_at
    draw()
  })
  return { picture, beside }
}

const before = version => desk.sheet.versions.find(other => other.id === version.source && other.picture)
export const isLarger = version => version?.state === 'done' && desk.cards.some(card => card.id === version.card && Object.values(card.takes).includes('larger')) && Boolean(before(version))

/** What it has become, and the way back. */
export function grown(version) {
  const old = before(version)
  return h('div', { class: 'what-moved' }, sizes([old.width, old.height], [version.width, version.height]), act('undo', say('moved.back'), { onclick: () => putOnTop(old.id) }))
}

const LARGE = .5, SMALLEST = 148, LARGEST = 400, NEARER = 2, RIM = 5
const lies = {}, aims = {}
/** A magnifier on the whole picture: as it was in its left half, as it is in its right. One picture point fills one point of the screen, more where the picture is shown as large as that already. */
export function magnified(version, name, whole) {
  const old = before(version), source = nameOf(desk.sheet.id, old.id)
  const images = [h('img', { alt: '', src: pictureAt(name, version.picture), draggable: 'false' }), h('img', { alt: '', src: pictureAt(source, old.picture), draggable: 'false' })]
  const glass = h('div', { class: 'glass', tabindex: '0', role: 'group', 'aria-label': say('larger.glass') }, images[0], h('div', {}, images[1]), h('span', {}, say('moved.before')), h('span', {}, say('larger.after')))
  const place = h('div', { class: 'magnified' }, whole, glass)
  let reach, size, across, hidden, untouched = !lies[name]

  /** `lies` says where the glass is, from 0 to 1 across what it can reach. It shows the same share of the picture, so that every corner can be seen. */
  function push(right, down) {
    const [x, y] = lies[name] = [lies[name][0] + right / reach[0], lies[name][1] + down / reach[1]].map(within)
    glass.style.translate = `${RIM + Math.round(x * reach[0])}px ${RIM + Math.round(y * reach[1])}px`
    for (const one of images) one.style.translate = `${Math.round(-x * hidden[0])}px ${Math.round(-y * hidden[1])}px`
  }
  function begin(aim) {
    lies[name] = aim.map((share, way) => within((share * size[way] - across / 2) / hidden[way]))
    push(0, 0)
  }
  glass.onpointerdown = event => {
    if (event.button) return
    event.preventDefault()
    untouched = false
    glass.focus({ preventScroll: true, focusVisible: false })
    glass.setPointerCapture(event.pointerId)
    let { clientX: x, clientY: y } = event
    glass.onpointermove = move => { push(move.clientX - x, move.clientY - y); x = move.clientX; y = move.clientY }
    glass.onpointerup = glass.onpointercancel = () => { glass.onpointermove = null }
  }
  glass.onkeydown = event => {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (way) untouched = false, event.preventDefault(), push(way[0] * 12, way[1] * 12)
  }
  new ResizeObserver(([{ contentRect: { width, height } }]) => {
    if (!width) return
    across = Math.round(Math.min(LARGEST, Math.max(SMALLEST, Math.min(width, height) * LARGE)))
    const wide = Math.max(version.width / devicePixelRatio, width * NEARER)
    size = [wide, wide * version.height / version.width]
    glass.style.setProperty('--across', `${across}px`)
    for (const { style } of images) Object.assign(style, { width: `${size[0]}px`, height: `${size[1]}px` })
    reach = [width - across - 2 * RIM, height - across - 2 * RIM]
    hidden = size.map(side => side - across)
    if (lies[name]) push(0, 0)
    else begin(aims[source] ?? [.5, .4])
  }).observe(place)
  // enlarged in the chat, or before the page was opened: the face to look at is not known yet
  if (!aims[source]) ask('ways_to_enlarge', { sheet: desk.sheet.id, version: old.id }).then(({ ok, result }) => {
    if (!ok) return
    aims[source] = result.look_at
    if (!size || !untouched) return
    glass.classList.add('glides')
    begin(result.look_at)
    setTimeout(() => glass.classList.remove('glides'), 500)
  })
  return place
}

const within = share => Math.min(1, Math.max(0, share))
