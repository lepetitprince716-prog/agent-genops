import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, drawnFromWords, nameOf, pictureAt } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { line } from '../moved/moved.js'
import { drawPens } from '../pens.js'
import { take } from '../taking.js'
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

/** What enlarging will give, before it is done: the size after it, the sheet it fills, and the time. */
export function largerOver(version, name, width, card, away) {
  const picture = h('div', { class: 'parts' }, h('div', { class: 'head' }, h('button', { type: 'button', class: 'act away', onclick: away }, say('desk.never_mind'))),
    h('div', { class: 'view' }, h('img', { src: pictureAt(name, version.picture, width), alt: version.idea })))
  const beside = h('div', { class: 'choosing' }), setting = card.settings.find(({ id }) => id === 'scale')
  const faces = desk.cards.find(({ takes }) => Object.values(takes).includes('places'))
  let known = null, way = null, scale = null, much = null

  function draw() {
    queueMicrotask(drawPens)
    if (!known) return beside.replaceChildren(h('p', { class: 'line quiet', role: 'status' }, say('parts.looking')))
    const times = scale ?? setting.default, its = taken(), size = [known.width, known.height].map(side => Math.round(side * times)), fills = paper(...size), sharp = strengthOf(card, its)
    const most = Math.sqrt(known.most / known.width / known.height), tooLarge = times > most
    beside.replaceChildren(
      h('p', { class: 'sizes' }, h('span', { class: 'quiet' }, `${known.width} × ${known.height}`), h('span', { class: 'quiet', 'aria-hidden': 'true' }, '→'), h('strong', {}, `${size[0]} × ${size[1]}`), h('span', {}, tooLarge ? say('larger.too_large') : fills ? say('larger.fills', { paper: fills }) : say('larger.screen'))),
      ...[known.small_faces > 0 && faces && h('p', { class: 'first-this' }, h('span', {}, say('larger.small_faces', { count: known.small_faces })), h('button', { type: 'button', class: 'act', onclick: () => take(faces.id) }, faces.name)), ways(known.ways, its, id => { way = id; much = null; draw() }), ruler({ ...setting, tested: setting.default }, scale, value => { scale = value }, draw), sharp && ruler(sharp, much, value => { much = value }, draw)].filter(Boolean),
      h('div', { class: 'start' }, h('span', { class: 'quiet' }, takes(its, (times / setting.default) ** 2)), button(card.name, start, tooLarge, its)))
  }

  const taken = () => known.ways.find(({ id, stands }) => way ? id === way : stands)
  const start = () => sendOrKeep('draw', { idea: drawnFromWords(version)?.idea || desk.sheet.title, card: card.id, model: taken().id, sheet: desk.sheet.id, settings: { picture: known.version, ...scale !== null && { scale }, ...much !== null && { detail: much } } }, true)

  draw()
  ask('ways_to_enlarge', { sheet: desk.sheet.id, version: version.id }).then(async answer => {
    if (!answer.ok) { await act('ways_to_enlarge', { sheet: desk.sheet.id, version: version.id }); return away() }
    known = answer.result
    aims[nameOf(desk.sheet.id, known.version)] = known.look_at
    draw()
  })
  return { picture, beside }
}

const before = version => desk.sheet.versions.find(other => other.id === version.source && other.picture)
export const isLarger = version => version?.state === 'done' && desk.cards.some(card => card.id === version.card && Object.values(card.takes).includes('larger')) && Boolean(before(version))

const whole = new Set()
/** Whether this picture is shown at its real size now, and the way to the other view. */
export const isClose = version => !whole.has(nameOf(desk.sheet.id, version.id))
export function closer(version, on) { whole[on ? 'delete' : 'add'](nameOf(desk.sheet.id, version.id)) }

const looked = {}, aims = {}
/** One picture point for each point of the screen. A pull moves the picture about under the window, the line shows how it was before. */
export function closeUp(version, name) {
  const old = before(version), place = h('div', { class: 'over close', tabindex: '0', role: 'group', 'aria-label': say('larger.real_size') })
  const images = [h('img', { alt: version.idea, src: pictureAt(name, version.picture), draggable: 'false' }), h('img', { alt: '', src: pictureAt(nameOf(desk.sheet.id, old.id), old.picture), draggable: 'false' })]
  const [x, y] = aims[nameOf(desk.sheet.id, old.id)] ?? [.5, .4], spot = looked[name] ??= { x, y }, size = [version.width / devicePixelRatio, version.height / devicePixelRatio]
  for (const image of images) Object.assign(image.style, { width: `${size[0]}px`, height: `${size[1]}px` })
  const grip = line(place)
  place.append(images[0], h('div', { class: 'behind' }, images[1]), grip)

  function lie() {
    const { width, height } = place.getBoundingClientRect()
    if (!width) return
    const [x, y] = [[size[0], width, 'x'], [size[1], height, 'y']].map(([whole, seen, way]) => {
      if (whole <= seen) return (seen - whole) / 2
      spot[way] = Math.min(1 - seen / whole / 2, Math.max(seen / whole / 2, spot[way]))
      return seen / 2 - spot[way] * whole
    })
    for (const image of images) image.style.translate = `${Math.round(x)}px ${Math.round(y)}px`
  }
  place.onpointerdown = event => {
    if (event.button || event.target.closest('.grip')) return
    event.preventDefault()
    place.focus({ preventScroll: true })
    place.setPointerCapture(event.pointerId)
    let { clientX: x, clientY: y } = event
    place.onpointermove = move => { spot.x -= (move.clientX - x) / size[0]; spot.y -= (move.clientY - y) / size[1]; x = move.clientX; y = move.clientY; lie() }
    place.onpointerup = place.onpointercancel = () => { place.onpointermove = null }
  }
  place.addEventListener('keydown', event => {
    const way = event.target === place && { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!way) return
    event.preventDefault()
    spot.x += way[0] * 80 / size[0]
    spot.y += way[1] * 80 / size[1]
    lie()
  })
  new ResizeObserver(lie).observe(place)
  return place
}
