import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, drawnFromWords, pictureAt } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { drawPens } from '../pens.js'
import { button, ruler, styled, takes, ways } from './beside.js'

styled()

const KINDS = ['face', 'hand']
const SMALLEST = .012

/**
 * Faces and hands that were found, numbered on the picture. A touch takes one or leaves it, a pull marks another.
 * `beside` is what lies on the sheet with the words: how many of which, by which model, how much is redrawn.
 */
export function partsOver(version, name, width, card, away) {
  let places = [], found = null, adds = 'face', way = null, denoise = null, pulled = null
  const rings = h('div', { class: 'rings' })
  const tools = Object.fromEntries(KINDS.map(kind => [kind, h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', onclick: () => { adds = kind; draw() } }, h('span', {}, say(`parts.mark.${kind}`)))]))
  const view = h('div', { class: 'view marking' }, h('img', { src: pictureAt(name, version.picture, width), alt: version.idea, draggable: 'false' }), rings)
  const picture = h('div', { class: 'parts' }, h('div', { class: 'head' }, h('div', { class: 'acts several' }, ...Object.values(tools)), h('button', { type: 'button', class: 'act away', onclick: away }, say('desk.never_mind'))), view)
  const beside = h('div', { class: 'choosing' })

  const chosen = () => places.filter(place => place.on)
  const taken = () => found?.ways.find(({ id, stands }) => way ? id === way : stands)

  function draw() {
    queueMicrotask(drawPens)
    for (const kind of KINDS) tools[kind].setAttribute('aria-pressed', kind === adds)
    rings.replaceChildren(...places.map(ring))
    if (!found) return beside.replaceChildren(h('p', { class: 'line quiet', role: 'status' }, say('parts.looking')))
    const its = taken(), dial = its?.dials.find(({ id }) => id === 'denoise')
    beside.replaceChildren(
      h('div', { class: 'several', role: 'group', 'aria-label': card.name }, ...KINDS.map(all)),
      ...[!places.length && h('p', { class: 'line', role: 'status' }, say('parts.none')), chosen().some(({ part }) => part === 'hand') && h('p', { class: 'line' }, say('parts.hands')),
        ways(found.ways, its, id => { way = id; denoise = null; draw() }),
        dial && ruler(dial, denoise, value => { denoise = value }, [say('parts.keeps'), say('parts.new')], draw)].filter(Boolean),
      h('div', { class: 'start' }, h('span', { class: 'quiet' }, takes(its, chosen().length)), button(say('parts.draw'), start, !chosen().length)))
  }

  function all(kind) {
    const its = places.filter(({ part }) => part === kind), on = its.filter(place => place.on).length
    return h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', disabled: !its.length, 'aria-pressed': String(on > 0), onclick: () => { for (const place of its) Object.assign(place, { on: !on, mine: true }); draw() } },
      say(`parts.count.${kind}`, { on, count: its.length }))
  }

  function ring(place, number) {
    const [left, top, right, bottom] = place.box
    return h('button', {
      type: 'button', class: `spot ${place.mine ? 'mine' : ''} ${bottom > .9 ? 'high' : ''}`, 'aria-pressed': String(Boolean(place.on)), 'aria-label': `${number + 1} ${say(`parts.${place.part}`)}`,
      style: `left:${left * 100}%;top:${top * 100}%;width:${(right - left) * 100}%;height:${(bottom - top) * 100}%`,
      onclick: () => { if (place.own) places = places.filter(other => other !== place); else Object.assign(place, { on: !place.on, mine: true }); draw() }
    }, h('b', {}, String(number + 1)))
  }

  const at = event => { const box = view.getBoundingClientRect(); return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height].map(side => Math.min(1, Math.max(0, side))) }
  view.onpointerdown = event => {
    if (event.button || event.target.closest('.spot')) return
    event.preventDefault()
    view.setPointerCapture(event.pointerId)
    const from = at(event)
    pulled = { part: adds, own: true, mine: true, on: true, box: [...from, ...from], from }
  }
  view.onpointermove = event => {
    if (!pulled) return
    const [x, y] = at(event), [left, top] = pulled.from
    pulled.box = [Math.min(left, x), Math.min(top, y), Math.max(left, x), Math.max(top, y)]
    rings.querySelector('.pulled')?.remove()
    const being = ring(pulled, places.length)
    being.classList.add('pulled')
    rings.append(being)
  }
  view.onpointerup = view.onpointercancel = event => {
    if (!pulled) return
    const { from, ...place } = pulled, [left, top, right, bottom] = place.box
    pulled = null
    if (event.type === 'pointerup' && right - left > SMALLEST && bottom - top > SMALLEST) places = [...places, place].sort((one, other) => one.box[0] + one.box[2] - other.box[0] - other.box[2])
    draw()
  }

  const start = () => sendOrKeep('draw', { idea: drawnFromWords(version)?.idea || desk.sheet.title, card: card.id, model: way ?? taken().id, sheet: desk.sheet.id, settings: {
    picture: version.id, places: chosen().map(({ part, box }) => ({ part, box })), ...denoise !== null && { denoise }
  } })

  draw()
  ask('find_parts', { sheet: desk.sheet.id, version: version.id }).then(async answer => {
    if (!answer.ok) { await act('find_parts', { sheet: desk.sheet.id, version: version.id }); return away() }
    found = answer.result
    places = [...found.places.map(place => ({ ...place, on: place.part === 'face' })), ...places]
    draw()
  })
  return { picture, beside }
}
