import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, nameOf, pictureAt } from '../state.js'
import { act as ask_for, putOnTop, sendOrKeep } from '../actions.js'
import { act } from '../sign.js'
import { drawPens } from '../pens.js'
import { begun } from '../begun.js'
import { button, takes } from '../finish/beside.js'
import { isAny, moved, none, pulled, ratios, shaped, shapeOf, SIDES, sizeWith } from './papers.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('beyond.css', import.meta.url).href }))

const GRIPS = [[-1, -1], [0, -1], [1, -1], [1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0]]
const NAMES = { '-1,-1': 'top_left', '0,-1': 'top', '1,-1': 'top_right', '1,0': 'right', '1,1': 'bottom_right', '0,1': 'bottom', '-1,1': 'bottom_left', '-1,0': 'left' }
/** The share of the table that the paper takes, so that there is always room to pull. */
const ROOM = .8
/** Room for the size, which is written under the paper. */
const UNDER = 44
const NEAR = 10, STEP = 1 / 50
const written = size => size.map(side => side.toLocaleString('en').replace(',', '\u2009')).join(' × ')

/** `sides` of the paper as places on something as large as the whole. */
const lies = (paper, size) => {
  const [wide, high] = sizeWith(paper, size)
  return { left: `${paper.left / wide * 100}%`, top: `${paper.top / high * 100}%`, width: `${size[0] / wide * 100}%`, height: `${size[1] / high * 100}%` }
}

/** The picture on the table with a grip on every edge and corner. What is pulled is blank paper. */
export function beyondOver(version, name, width, card, away) {
  const size = [version.width, version.height], work = begun('paperOn', name + version.picture), keep = () => work.keep(touched || words ? { paper, touched, words } : null)
  let known = null, paper = none(), touched = false, shape = '', scale = 0, pulling = false, words = ''

  const image = h('img', { src: pictureAt(name, version.picture, width), alt: version.idea, draggable: 'false' })
  const grips = GRIPS.map(grip => h('button', { type: 'button', class: 'pull', role: 'slider', 'data-way': grip.join(), 'aria-label': say(`beyond.pull.${NAMES[grip]}`), 'aria-valuemin': '0', onpointerdown: event => pull(event, grip), onkeydown: event => nudge(event, grip) }))
  const tag = h('p', { class: 'measure', role: 'status' })
  const sheet = h('div', { class: 'more-paper' }, image, ...grips, tag)
  const field = h('div', { class: 'table-top' }, sheet)
  const picture = h('div', { class: 'beyond-tool' }, h('div', { class: 'head' }, h('button', { type: 'button', class: 'act away', onclick: away }, say('desk.never_mind'))), field)
  const beside = h('div', { class: 'choosing' })
  const text = h('textarea', { rows: 1, maxlength: 600, placeholder: say('beyond.what'), 'aria-label': say('beyond.what'), oninput: event => { words = event.target.value; keep(); slip.classList.toggle('empty', !words) },
    onkeydown: event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); if (ready()) start() } } })
  const slip = h('div', { class: 'slip empty', onclick: () => text.focus() }, text)

  const shapes = () => known ? ratios(known.shapes) : []
  /** Nothing is pulled yet: one step back on every side is what the button does, and it shows as a line around the picture. */
  const wanted = () => touched ? paper : known?.paper ?? none()
  const tooLarge = () => { const [wide, high] = sizeWith(wanted(), size); return known && (wide * high > known.most || wide > size[0] * known.times || high > size[1] * known.times) }
  const ready = () => known && isAny(wanted()) && !tooLarge()

  function fit() {
    const { clientWidth: wide, clientHeight: high } = field
    if (!wide || pulling) return
    const [across, down] = sizeWith(wanted(), size)
    scale = Math.min(wide * ROOM / across, high * ROOM / down, (high - UNDER - 20) / down)
    const [here, there] = sizeWith(paper, size)
    place((wide - here * scale) / 2, Math.max((high - there * scale - UNDER) / 2, (wanted().top - paper.top) * scale + 10))
  }

  let corner = [0, 0]
  function place(x, y) {
    corner = [x, y]
    const [across, down] = sizeWith(paper, size)
    Object.assign(sheet.style, { left: `${x}px`, top: `${y}px`, width: `${across * scale}px`, height: `${down * scale}px` })
    Object.assign(image.style, lies(paper, size))
    const [wide, high] = sizeWith(wanted(), size)
    shape = shapeOf([wide, high], shapes())
    tag.replaceChildren(h('b', {}, written([wide, high])), h('span', {}, tooLarge() ? say('beyond.too_large') : shape ? say(`beyond.shape.${shape}`) : ''))
    sheet.classList.toggle('offered', !touched)
    sheet.classList.toggle('holds', Boolean(shape) && pulling)
    const ghost = wanted()
    for (const side of SIDES) sheet.style.setProperty(`--${side}`, `${touched ? 0 : ghost[side] * scale}px`)
    grips.forEach((grip, number) => grip.setAttribute('aria-valuenow', GRIPS[number].map((way, axis) => way < 0 ? paper[['left', 'top'][axis]] : way > 0 ? paper[['right', 'bottom'][axis]] : 0).reduce((sum, value) => sum + value)))
  }

  function pull(event, grip) {
    if (event.button) return
    event.preventDefault()
    event.stopPropagation()
    const its = event.currentTarget, began = { ...paper }, [left, top] = corner, from = [event.clientX, event.clientY]
    its.focus({ preventScroll: true, focusVisible: false })
    its.setPointerCapture(event.pointerId)
    pulling = true
    field.classList.add('pulls')
    its.onpointermove = move => {
      const by = [move.clientX - from[0], move.clientY - from[1]].map(way => way / scale)
      if (!touched && Math.hypot(...by) * scale < 4) return
      touched = true
      paper = pulled(began, size, grip, by, { all: move.shiftKey && grip.every(Boolean), near: NEAR / scale, known: shapes() }).paper
      place(left + (began.left - paper.left) * scale, top + (began.top - paper.top) * scale)
    }
    its.onpointerup = its.onpointercancel = () => {
      its.onpointermove = its.onpointerup = its.onpointercancel = null
      pulling = false
      field.classList.remove('pulls')
      settle()
    }
  }

  function nudge(event, grip) {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!way) return
    event.preventDefault()
    touched = true
    const by = way.map((step, axis) => step * size[axis] * STEP)
    paper = pulled(paper, size, grip, by, { all: event.shiftKey && grip.every(Boolean) }).paper
    settle()
  }

  image.onpointerdown = event => {
    if (event.button || !touched) return
    event.preventDefault()
    const began = { ...paper }, from = [event.clientX, event.clientY]
    image.setPointerCapture(event.pointerId)
    field.classList.add('pulls')
    image.onpointermove = move => { paper = moved(began, (move.clientX - from[0]) / scale, (move.clientY - from[1]) / scale); place(...corner) }
    image.onpointerup = image.onpointercancel = () => { image.onpointermove = image.onpointerup = image.onpointercancel = null; field.classList.remove('pulls'); draw() }
  }

  function take({ ratio, either }) {
    touched = true
    paper = shaped(either && size[1] > size[0] ? 1 / ratio : ratio, size)
    settle()
  }

  const option = its => {
    const ratio = its.either && size[1] > size[0] ? 1 / its.ratio : its.ratio, side = Math.sqrt(340 * ratio)
    return h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(touched && !isStep() && shape === its.id), onclick: () => take(its) }, h('i', { style: `width:${side}px;height:${side / ratio}px` }), h('span', {}, say(`beyond.shape.${its.id}`)))
  }

  /** Once more on every side, as far as the first time. */
  function stepBack() {
    const step = known.paper
    paper = touched ? Object.fromEntries(SIDES.map(side => [side, paper[side] + step[side]])) : { ...step }
    touched = true
    settle()
  }
  const isStep = () => !touched || SIDES.every(side => paper[side] && paper[side] / known.paper[side] === paper.left / known.paper.left)
  const back = () => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(isStep()), onclick: stepBack }, h('i', { class: 'farther' }), h('span', {}, say('beyond.step_back')))

  function draw() {
    if (known) keep()
    fit()
    queueMicrotask(drawPens)
    if (!known) return beside.replaceChildren(h('p', { class: 'line quiet', role: 'status' }, say('beyond.looking')))
    if (!slip.isConnected) beside.replaceChildren(slip, options, start_)
    options.replaceChildren(back(), ...known.shapes.filter(one => one.outside).map(option))
    start_.replaceChildren(...[known.clear && h('p', { class: 'line quiet' }, say('beyond.clear')), touched && act('undo', say('beyond.again'), { onclick: () => { touched = false; paper = none(); draw() } }), h('span', { class: 'quiet' }, takes(its())), button(say('desk.draw'), start, !ready(), its())].filter(Boolean))
  }
  const settle = () => { draw(); if (ready()) time() }
  const options = h('div', { class: 'several shapes', role: 'group', 'aria-label': say('beyond.shapes') }), start_ = h('div', { class: 'start' })
  const its = () => known.ways.find(({ stands }) => stands)

  /** The more paper, the more rings: the time is asked for again whenever the hand rests. */
  async function time() {
    const asked = wanted(), answer = await ask('lay_paper', { sheet: desk.sheet.id, version: version.id, paper: asked })
    if (!answer.ok || SIDES.some(side => asked[side] !== wanted()[side])) return
    known.ways = answer.result.ways
    draw()
  }

  const start = () => sendOrKeep('draw', { idea: words.trim() || card.name, ...!words.trim() && { gone: true }, card: card.id, sheet: desk.sheet.id, settings: { paper: { ...wanted(), of: version.id } } }, true)

  new ResizeObserver(fit).observe(field)
  draw()
  ask('lay_paper', { sheet: desk.sheet.id, version: version.id }).then(async answer => {
    if (!answer.ok) { await ask_for('lay_paper', { sheet: desk.sheet.id, version: version.id }); return away() }
    known = answer.result
    if (work.had) ({ paper, touched, words } = work.had), text.value = words, slip.classList.toggle('empty', !words)
    if (desk.next.trim()) { words = text.value = desk.next.trim(); slip.classList.remove('empty') }
    draw()
  })
  return { picture, beside }
}

const before = version => desk.sheet.versions.find(other => other.id === version?.source && other.picture)
const paperOf = version => version?.settings?.paper
export const isGrown = version => Boolean(paperOf(version) && before(version))
export const grownRatio = version => { const old = before(version), [wide, high] = sizeWith(paperOf(version), [old.width, old.height]); return wide / high }

/** While it is drawn: the old picture lies where it will be, and the paper fills around it. */
export function growing(version) {
  const old = before(version)
  return h('div', { class: 'view grows' }, h('img', { class: 'growing', alt: '', hidden: true }), h('img', { class: 'old-one', alt: '', src: pictureAt(nameOf(desk.sheet.id, old.id), old.picture, 1280), style: Object.entries(lies(paperOf(version), [old.width, old.height])).map(pair => pair.join(':')).join(';') }))
}

/** The finished one. A line shows for a moment where the old picture ended, and again while one points at the words below. */
export function grownOver(version, whole) {
  const old = before(version)
  return h('div', { class: 'grown-over' }, whole, h('i', { class: 'old-edge', 'aria-hidden': 'true', style: Object.entries(lies(paperOf(version), [old.width, old.height])).map(pair => pair.join(':')).join(';') }))
}

export function grownTold(version) {
  const old = before(version)
  return h('div', { class: 'what-moved' }, h('p', { tabindex: '0', class: 'where-old' }, `${written([old.width, old.height])} → `, h('b', {}, written([version.width, version.height])), ' ', say('beyond.inside')), act('undo', say('moved.back'), { onclick: () => putOnTop(old.id) }))
}
