import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, drawnFromWords, pictureAt } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { button } from '../finish/beside.js'
import { drawPens } from '../pens.js'
import { circling } from '../grade/circling.js'
import { begun } from '../begun.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('apart.css', import.meta.url).href }))

const TAP = 6, SOLID = 100

/** How solid a thing is under a point, from its cover drawn small. */
function feeler(address, done) {
  const canvas = document.createElement('canvas'), image = new Image()
  let data = null
  image.onload = () => {
    const scale = Math.min(1, 400 / Math.max(image.naturalWidth, image.naturalHeight))
    Object.assign(canvas, { width: Math.max(1, Math.round(image.naturalWidth * scale)), height: Math.max(1, Math.round(image.naturalHeight * scale)) })
    const brush = canvas.getContext('2d', { willReadFrequently: true })
    brush.drawImage(image, 0, 0, canvas.width, canvas.height)
    data = brush.getImageData(0, 0, canvas.width, canvas.height).data
    done?.()
  }
  image.src = address
  return (x, y) => data && x >= 0 && y >= 0 && x < 1 && y < 1 ? data[(Math.floor(y * canvas.height) * canvas.width + Math.floor(x * canvas.width)) * 4 + 3] : 0
}
export { feeler }

/**
 * What can come off lies a little above the picture, with its name. A touch puts a thing back or lifts it again, a line around something else lifts that too.
 * `beside` is the list, from the front to the back.
 */
export function liftingOver(version, name, width, card, away) {
  const which = { sheet: desk.sheet.id, version: version.id }, address = pictureAt(name, version.picture, width)
  const work = begun('apartOn', name)
  let things = [], looking = true, fetch = '', trouble = '', turn = 0, tapped = false, fresh = null
  const circles = []
  const lifted = h('div', { class: 'things-up' }), pencil = circling(version.width, version.height, drawn => { if (drawn) circled(drawn) })
  pencil.element.setAttribute('aria-label', say('apart.circle'))
  const view = h('div', { class: 'view lifting' }, h('img', { src: address, alt: version.idea, draggable: 'false' }), lifted, pencil.element)
  const picture = h('div', { class: 'parts' }, h('div', { class: 'head' }, h('span', { class: 'line quiet' }, say('apart.circle'))), view)
  const beside = h('div', { class: 'choosing apart' })
  const on = () => things.filter(thing => thing.on)

  const keep = () => looking || work.keep(things.map(({ on, mine, set, ...thing }) => ({ ...told(thing), on, mine, set })))
  function draw() {
    keep()
    queueMicrotask(() => drawPens())
    view.classList.toggle('looks', looking)
    const above = things.filter(thing => thing.on).reverse()
    lifted.replaceChildren(...above.map(({ cover }) => h('div', { class: 'thing-up' }, h('img', { src: address, alt: '', draggable: 'false', style: `mask-image: url("${cover}"); -webkit-mask-image: url("${cover}")` }))),
      ...above.map(thing => thing.tag = h('span', { class: `tag ${thing.mine ? 'mine' : ''} ${thing.box[1] < .08 ? 'low' : ''}`, style: `left: ${(thing.box[0] + thing.box[2]) * 50}%; top: ${thing.box[1] * 100}%` }, thing.name)))
    beside.replaceChildren(...[
      looking && h('p', { class: 'line quiet', role: 'status' }, say('apart.looking')),
      trouble && h('p', { class: 'line', role: 'status' }, trouble),
      things.length > 0 && h('ol', { class: 'things', 'aria-label': say('apart.order') }, ...things.map(row)),
      h('div', { class: 'foot' }, h('span', { class: 'quiet' }, things.length > 1 ? say('apart.order') : ''), button(say('apart.go'), start, looking || !on().length, { fetch }))].filter(Boolean))
  }

  const row = thing => h('li', { class: thing.on ? '' : 'off' },
    h('label', { class: thing.set ? 'takes-it yours' : 'takes-it' }, h('input', { type: 'checkbox', checked: thing.on, 'aria-label': thing.name, onchange: () => turned(thing) }), h('span', { class: 'face' }, h('img', { src: address, alt: '', style: shown(thing) }))),
    h('input', { type: 'text', value: thing.name, maxlength: 60, 'aria-label': say('apart.name'), class: thing.mine ? 'mine' : '', ...wholeAtFirst(thing), oninput: event => { Object.assign(thing, { name: event.target.value, mine: true }); keep(); event.target.classList.add('mine'); if (thing.on) { thing.tag.textContent = thing.name; thing.tag.classList.add('mine') } } }))

  const turned = thing => { Object.assign(thing, { on: !thing.on, set: true }); draw() }

  /** A name nobody gave goes as a whole when somebody begins to write. */
  function wholeAtFirst(thing) {
    let first = false
    return { onpointerdown: event => { first = !thing.mine && document.activeElement !== event.target }, onclick: event => { if (first) event.target.select(); first = false } }
  }

  /** The thing itself, as large as its small window lets it be. */
  function shown({ box: [left, top, right, bottom], cover }) {
    const across = (right - left) * version.width, down = (bottom - top) * version.height, scale = 44 / Math.max(across, down)
    return `width: ${version.width * scale}px; height: ${version.height * scale}px; left: ${22 - (left + right) / 2 * version.width * scale}px; top: ${22 - (top + bottom) / 2 * version.height * scale}px; mask-image: url("${cover}"); -webkit-mask-image: url("${cover}")`
  }

  function free() {
    for (let number = 1; ; number++) {
      const name = say('apart.number', { number })
      if (!things.some(thing => thing.name === name)) return name
    }
  }

  const told = ({ name, box, mark, by_itself }) => ({ name: name.trim(), box, ...mark && { mark }, ...by_itself && { by_itself } })

  async function look(wanted) {
    const mine = ++turn
    looking = true
    trouble = ''
    draw()
    for (;;) {
      const answer = await ask('find_layers', { ...which, things: wanted, wait: true })
      if (mine !== turn || !view.isConnected) return
      if (!answer.ok) {
        looking = false
        if (['no_things', 'nothing_marked'].includes(answer.trouble?.code)) { trouble = answer.trouble.say; return draw() }
        await act('find_layers', { ...which, things: wanted })
        return away()
      }
      fetch = answer.result.fetch
      if (!answer.result.ready) continue
      const before = things.length ? things : work.had ?? []
      things = answer.result.things.map(thing => {
        const old = before.find(other => other.mark ? other.mark === thing.mark : other.box.join() === thing.box.join())
        return { ...thing, name: old?.name ?? (thing.mark ? '' : thing.name), on: old?.on ?? true, set: old?.set ?? false, mine: old?.mine ?? Boolean(thing.mark), solid: feeler(thing.cover) }
      })
      fresh = null
      for (const thing of things.filter(({ name }) => !name)) { thing.name = free(); fresh ??= thing }
      looking = false
      if (circles.length) return lift()
      draw()
      return beside.querySelectorAll('.things input[type=text]')[things.indexOf(fresh)]?.select()
    }
  }

  async function circled(drawing) {
    pencil.undo()
    if (tapped) return
    circles.push(drawing)
    if (!looking) lift()
  }

  /** One after the other: what was circled while the last one was still looked for waits its turn. */
  async function lift() {
    looking = true
    draw()
    const marks = []
    while (circles.length) {
      const marked = await act('mark_drawn', { ...which, drawing: circles.shift() })
      if (marked) marks.push({ name: '', mark: marked.mark })
    }
    look([...things.map(told), ...marks])
  }

  let from = null
  view.addEventListener('pointerdown', event => { from = [event.clientX, event.clientY] }, true)
  view.addEventListener('pointermove', event => { if (from && Math.hypot(event.clientX - from[0], event.clientY - from[1]) > TAP) from = null }, true)
  view.addEventListener('pointerup', event => {
    const box = view.getBoundingClientRect(), [x, y] = [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height]
    if (!from) return
    const thing = things.find(({ solid }) => solid(x, y) > SOLID)
    event.stopPropagation()
    tapped = true
    pencil.element.dispatchEvent(new PointerEvent('pointercancel', { pointerId: event.pointerId }))
    tapped = false
    if (!thing) return
    turned(thing)
  }, true)

  const start = () => sendOrKeep('draw', { idea: drawnFromWords(version)?.idea || desk.sheet.title, card: card.id, sheet: desk.sheet.id, settings: { picture: version.id, things: on().map(told) } }, true)

  draw()
  look((work.had ?? []).map(told))
  return { picture, beside }
}
