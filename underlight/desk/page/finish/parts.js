import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, drawnFromWords, nameOf, pictureAt } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { drawPens } from '../pens.js'
import { take } from '../taking.js'
import { begun } from '../begun.js'
import { button, ruler, strengthOf, styled, takes, ways } from './beside.js'

styled()

const KINDS = ['face', 'hand']
const SMALLEST = .012, USUAL = .22, PULLS = 4, STEP = .01

const inside = value => Math.min(1, Math.max(0, value))
const drawn = ([x, y], right, down) => [inside(Math.min(x, x + right)), inside(Math.min(y, y + down)), inside(Math.max(x, x + right)), inside(Math.max(y, y + down))]
const larger = ([left, top, right, bottom], wider, higher) => [left, top, Math.min(1, Math.max(left + SMALLEST, right + wider)), Math.min(1, Math.max(top + SMALLEST, bottom + higher))]
function moved([left, top, right, bottom], x, y) {
  const across = Math.min(1 - right, Math.max(-left, x)), down = Math.min(1 - bottom, Math.max(-top, y))
  return [left + across, top + down, right + across, bottom + down]
}

/** Words of ours are set again afterwards, so the places are chosen on the picture under them. */
export function withoutWords(version) {
  const source = version.card === desk.lettering && desk.sheet.versions.find(other => other.id === version.source)
  return source ? withoutWords(source) : version
}

/**
 * Faces and hands that were found, numbered on the picture. A touch takes one or leaves it, a pull moves it or, at its knob, makes it larger. Where nothing is, both mark another.
 * A ring keeps its number.
 * `beside` is what lies on the sheet with the words: how many of which, by which model, how much is redrawn.
 */
export function partsOver(version, name, width, card, away) {
  const work = begun('partsOn', name + version.picture), bare = withoutWords(version)
  let places = [], found = null, adds = 'face', way = null, much = null, last = null
  const rings = h('div', { class: 'rings' })
  const tools = Object.fromEntries(KINDS.map(kind => [kind, h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', onclick: () => { adds = kind; draw() } }, h('span', {}, say(`parts.mark.${kind}`)))]))
  const view = h('div', { class: 'view marking' }, h('img', { src: pictureAt(bare === version ? name : nameOf(desk.sheet.id, bare.id), bare.picture, width), alt: version.idea, draggable: 'false' }), rings)
  const picture = h('div', { class: 'parts' }, h('div', { class: 'head' }, h('div', { class: 'acts several' }, ...Object.values(tools)), h('button', { type: 'button', class: 'act away', onclick: away }, say('desk.never_mind'))), view)
  const beside = h('div', { class: 'choosing' }), circle = desk.cards.find(({ id }) => id === desk.circle)

  const chosen = () => places.filter(place => place.on)
  const taken = () => found?.ways.find(({ id, stands }) => way ? id === way : stands)

  const keep = () => found && work.keep({ places, way, much })
  function draw() {
    keep()
    queueMicrotask(drawPens)
    for (const kind of KINDS) tools[kind].setAttribute('aria-pressed', kind === adds)
    const focused = [...rings.children].indexOf(document.activeElement)
    rings.replaceChildren(...places.map(ring))
    rings.children[focused]?.focus({ preventScroll: true })
    if (!found) return beside.replaceChildren(h('p', { class: 'line quiet', role: 'status' }, say('parts.looking')))
    const its = taken(), dial = strengthOf(card, its)
    beside.replaceChildren(
      h('div', { class: 'several', role: 'group', 'aria-label': card.name }, ...KINDS.map(all)),
      ...[its?.id === 'clear' && chosen().some(({ large }) => large) && h('p', { class: 'line quiet' }, say('parts.large')), !places.length && h('p', { class: 'line', role: 'status' }, say('parts.none')), chosen().some(({ part }) => part === 'hand') && h('p', { class: 'first-this' }, h('span', {}, say('parts.hands')), circle && h('button', { type: 'button', class: 'act', onclick: () => take(circle.id) }, circle.name)),
        ways(found.ways, its, id => { way = id; much = null; draw() }),
        dial && ruler(dial, much, value => { much = value; keep() }, draw)].filter(Boolean),
      h('div', { class: 'start' }, h('span', { class: 'quiet' }, takes(its, chosen().length)), button(say('parts.draw'), start, !chosen().length, its)))
  }

  function all(kind) {
    const its = places.filter(({ part }) => part === kind), on = its.filter(place => place.on).length
    return h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', disabled: !its.length, 'aria-pressed': String(on > 0), onclick: () => { for (const place of its) Object.assign(place, { on: !on, mine: true }); draw() } },
      say(`parts.count.${kind}`, { on, count: its.length }))
  }

  function ring(place, number) {
    const element = h('button', { type: 'button', class: 'spot', 'aria-label': `${number + 1} ${say(`parts.${place.part}`)}`, onclick: event => { if (!event.detail) touch(place) }, onkeydown: event => nudge(event, place) }, h('i'), h('b', {}, String(number + 1)))
    lie(element, place)
    return element
  }

  function lie(element, place) {
    const [left, top, right, bottom] = place.box
    element.classList.toggle('mine', Boolean(place.mine))
    element.classList.toggle('high', bottom > .9)
    element.classList.toggle('last', place === last)
    element.setAttribute('aria-pressed', String(Boolean(place.on)))
    Object.assign(element.style, { left: `${left * 100}%`, top: `${top * 100}%`, width: `${(right - left) * 100}%`, height: `${(bottom - top) * 100}%` })
  }

  function touch(place) { Object.assign(place, { on: !place.on, mine: true }); last = place; draw() }
  function change(place, box) { Object.assign(place, { box, on: true, mine: true }); last = place }

  function nudge(event, place) {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!way) return
    event.preventDefault()
    change(place, (event.shiftKey ? larger : moved)(place.box, way[0] * STEP, way[1] * STEP))
    draw()
  }

  const at = event => { const box = view.getBoundingClientRect(); return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height] }

  /** As large as the others of its kind, for a touch where nothing was found. */
  function usual([x, y]) {
    const { width, height } = view.getBoundingClientRect(), others = found?.places.filter(({ part }) => part === adds) ?? [], across = others.length ? others.reduce((sum, { box }) => sum + box[2] - box[0], 0) / others.length : USUAL * Math.min(width, height) / width
    const down = across * width / height
    return moved([0, 0, across, Math.min(1, down)], x - across / 2, y - down / 2)
  }

  view.onpointerdown = event => {
    if (event.button) return
    event.preventDefault()
    view.setPointerCapture(event.pointerId)
    const element = event.target.closest('.spot'), from = at(event), place = element && places[[...rings.children].indexOf(element)]
    const its = place ?? { part: adds, on: true, mine: true, box: [...from, ...from] }, was = its.box, does = !place ? drawn : event.target.closest('i') ? larger : moved
    let pulled = false, shown = element
    element?.focus({ preventScroll: true, focusVisible: false })
    view.onpointermove = move => {
      pulled ||= Math.hypot(move.clientX - event.clientX, move.clientY - event.clientY) > PULLS
      if (!pulled) return
      const [x, y] = at(move)
      change(its, does(was, x - from[0], y - from[1]))
      if (!shown) rings.append(shown = ring(its, places.length))
      lie(shown, its)
    }
    view.onpointerup = view.onpointercancel = up => {
      view.onpointermove = view.onpointerup = view.onpointercancel = null
      if (up.type === 'pointercancel') its.box = was
      else if (!place) {
        if (its.box[2] - its.box[0] < SMALLEST || its.box[3] - its.box[1] < SMALLEST) change(its, usual(from))
        places.push(its)
      } else if (!pulled) return touch(place)
      draw()
    }
  }

  const start = () => sendOrKeep('draw', { idea: drawnFromWords(version)?.idea || desk.sheet.title, card: card.id, model: way ?? taken().id, sheet: desk.sheet.id, settings: {
    picture: version.id, places: chosen().map(({ part, box }) => ({ part, box })), ...much !== null && { [strengthOf(card, taken()).id]: much }
  } }, true)

  draw()
  ask('find_parts', { sheet: desk.sheet.id, version: bare.id }).then(async answer => {
    if (!answer.ok) { await act('find_parts', { sheet: desk.sheet.id, version: version.id }); return away() }
    found = answer.result
    places = work.had ? [...work.had.places, ...places] : [...found.places.map(place => ({ ...place, on: place.part === 'face' })), ...places]
    if (work.had) ({ way, much } = work.had)
    draw()
  })
  return { picture, beside }
}
