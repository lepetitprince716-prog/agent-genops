import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { follow } from './moment.js'
import { elementOf, isInner, markOf, standing } from './table.js'
import { clear, traced, way } from './ways.js'

const NS = 'http://www.w3.org/2000/svg', page = document.documentElement
const HIDDEN = -1, PANELS = ['-10', '-20']
const STACK = 10, PEGS = 21
/** What an arrow stands for when several things go the same way: a colour, and the types it is for. */
const KINDS = { picture: ['VIDEO', 'IMAGE', 'LATENT', 'MASK'], words: ['CONDITIONING', 'STRING'], numbers: [] }
const COLOURS = { picture: 'var(--ul-picture)', words: 'var(--ul-words)', numbers: 'var(--ul-model)' }

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('./drawing.css', import.meta.url) }))

const layer = document.createElementNS(NS, 'svg')
layer.setAttribute('class', 'ul-arrows')
layer.innerHTML = `<defs><filter id="ul-wax" x="-30%" y="-60%" width="160%" height="220%"><feTurbulence type="fractalNoise" baseFrequency=".5" numOctaves="2" seed="9" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="2.2" result="d"/><feColorMatrix in="n" values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 -5 0 0 0 4.5" result="g"/><feComposite in="d" in2="g" operator="in"/></filter><filter id="ul-wax-long" filterUnits="userSpaceOnUse" x="-10" y="-6" width="4000" height="26"><feTurbulence type="fractalNoise" baseFrequency=".5" numOctaves="2" seed="9" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="2.2" result="d"/><feColorMatrix in="n" values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 -5 0 0 0 4.5" result="g"/><feComposite in="d" in2="g" operator="in"/></filter></defs>`
/** Arrows in a free gutter lie above the shadows of the sheets, the others below the sheets. */
const under = document.createElementNS(NS, 'svg')
under.setAttribute('class', 'ul-arrows under')
const drawn = new Map()

/** Arrows stand between sheets. Between ComfyUI's own nodes, and where the person bent a line by hand, ComfyUI's lines stay. */
const between = graph => page.hasAttribute('data-underlight-sheet') && markOf(graph) && !graph.reroutes?.size && !graph.floatingLinks?.size
  && (!isInner(graph) || arrowsOf(graph) || graph.nodes.some(node => node.subgraph))

/** The pairs an inner sheet wants arrows for, where the file says so. */
const arrowsOf = graph => isInner(graph) && graph.extra?.underlight?.arrows

/** A hidden link of ComfyUI's has only a name at each end. It is written in the file and nowhere on the link. */
let hidden = null
function hiddenIn(graph) {
  if (hidden?.graph !== graph) {
    const { links = [], extra } = graph.asSerialisable()
    hidden = { graph, ids: new Set([...links.filter(link => link.hidden).map(link => String(link.id)), ...Object.entries(extra?.linkPresentation ?? {}).filter(([, its]) => its.hidden).map(([id]) => id)]) }
  }
  return hidden.ids
}
api.addEventListener('graphChanged', () => { hidden = null })

function wipe() {
  delete page.dataset.ulArrows
  for (const { mark } of drawn.values()) mark.remove()
  drawn.clear()
}

function boxOf(node, element) {
  const [left, down] = node.pos, top = down - window.LiteGraph.NODE_TITLE_HEIGHT
  return { left, top: top - PEGS, right: left + element.offsetWidth, bottom: top + element.offsetHeight, edges: node.subgraph ? STACK : 0, element }
}

function panelOf(node) {
  const [left, top] = node.pos, [wide, high] = node.size
  return { left, top, right: left + wide, bottom: top + high, edges: 0 }
}

function paint(canvas) {
  const pane = document.querySelector('[data-testid=transform-pane]'), { graph } = canvas
  if (!pane) return
  if (layer.parentNode !== pane) pane.prepend(under, layer)
  const boxes = new Map()
  for (const node of graph.nodes) {
    const element = elementOf(node)
    if (element) boxes.set(String(node.id), boxOf(node, element))
  }
  const inner = isInner(graph), wanted = arrowsOf(graph), unseen = hiddenIn(graph)
  if (inner && document.querySelector('[data-subgraph-io-panel]')?.checkVisibility({ visibilityProperty: true, opacityProperty: true })) {
    boxes.set(PANELS[0], panelOf(graph.inputNode))
    boxes.set(PANELS[1], panelOf(graph.outputNode))
  }
  const pairs = new Map((wanted || []).map(([from, to, kind]) => [`${from} ${to}`, { links: [], kind, asked: true }]))
  for (const link of graph.links.values()) {
    const key = `${link.origin_id} ${link.target_id}`
    if (!pairs.has(key)) pairs.set(key, { links: [] })
    pairs.get(key).links.push(link)
  }
  const kept = new Set(), came = new Map(), first = key => boxes.get(key.split(' ')[0])?.left ?? 0
  for (const [key, { links, kind, asked }] of [...pairs].sort(([one], [other]) => first(one) - first(other))) {
    const ends = key.split(' '), [from, to] = ends.map(id => boxes.get(id)), seen = links.filter(link => !unseen.has(String(link.id)))
    const lies = from && to && way(from, to, came.get(ends[0]))
    const fits = () => asked || (!inner ? seen.length : lies.plain && (!wanted || ends.some(id => PANELS.includes(id))) && clear(lies, boxes, ends))
    const its = lies && fits() ? lies : null
    const path = its && new Path2D(traced(its))
    for (const link of links) {
      link.path = path && seen.includes(link) ? path : undefined
      if (!link.path) continue
      link._pos = [its.x + its.end[0] / 2, its.y + its.end[1] / 2]
      canvas.renderedPaths?.add(link)
    }
    if (!its) continue
    kept.add(key)
    if (its.turn === 0) came.set(ends[1], Math.min(its.y + its.end[1], came.get(ends[1]) ?? Infinity))
    put(key, its, COLOURS[inner ? kind ?? kindOf(links) : 'picture'], to.element, clear(its, boxes, ends) ? layer : under)
  }
  for (const [key, { mark }] of drawn) if (!kept.has(key)) mark.remove(), drawn.delete(key)
  page.dataset.ulArrows = ''
}

const kindOf = links => Object.keys(KINDS).find(kind => links.some(link => KINDS[kind].includes(link.type))) ?? 'numbers'

function put(key, { x, y, turn, shaft, head }, colour, into, on) {
  let its = drawn.get(key)
  if (!its) {
    const mark = document.createElementNS(NS, 'g')
    mark.innerHTML = '<path pathLength="1"/><path pathLength="1" class="lit"/>'
    drawn.set(key, its = { mark, said: '' })
  }
  if (its.mark.parentNode !== on) on.append(its.mark)
  if (its.into !== into) Object.assign(its, { into }), light(its)
  const said = [x, y, turn, shaft, head, colour].join()
  if (said === its.said) return
  its.said = said
  its.mark.setAttribute('transform', `translate(${x} ${y}) rotate(${turn})`)
  its.mark.style.setProperty('--ul-line', colour)
  for (const path of its.mark.children) path.setAttribute('d', shaft + head)
}

/** The arrow into the picture that comes up, or into the sheet at work when none does. */
const light = ({ mark, into }) => mark.toggleAttribute('data-lit', page.dataset.ulPhase === 'drawing'
  && Boolean(into?.matches(document.querySelector('[data-ul-developing]') ? '[data-ul-developing]' : '[data-ul-lit]')))

let stock = null, itsOwn = false, silent = false
function drawConnections(context, nodes, graph = this.graph, ...rest) {
  if (silent || graph !== this.graph || !between(graph)) {
    if (graph === this.graph) wipe()
    return stock.call(this, context, nodes, graph, ...rest)
  }
  const mode = this.links_render_mode
  this.links_render_mode = HIDDEN
  try {
    stock.call(this, context, nodes, graph, ...rest)
  } finally {
    this.links_render_mode = mode
  }
  mode === HIDDEN ? wipe() : paint(this)
}

function take() {
  const { canvas } = app
  if (stock) {
    if (canvas.drawConnections !== drawConnections) silent = true, wipe()
    return
  }
  if (!canvas.drawConnections) return
  itsOwn = Object.hasOwn(canvas, 'drawConnections')
  stock = canvas.drawConnections
  canvas.drawConnections = drawConnections
}

function giveBack() {
  wipe()
  if (!stock || app.canvas.drawConnections !== drawConnections) return
  if (itsOwn) app.canvas.drawConnections = stock
  else delete app.canvas.drawConnections
  stock = null
}

standing((sheets, why) => {
  if (why === 'left') return giveBack()
  hidden = null
  take()
  app.canvas.setDirty(true, true)
})
/** After everybody who follows has said which sheet is lit. */
follow(() => queueMicrotask(() => drawn.forEach(light)))

/** Dots are seen while a line is pulled, or nobody could connect anything. */
const pulling = () => page.toggleAttribute('data-ul-pulling', Boolean(stock && app.canvas?.linkConnector?.isConnecting))
addEventListener('pointermove', event => event.buttons && pulling(), { capture: true, passive: true })
for (const end of ['pointerup', 'pointercancel']) addEventListener(end, () => setTimeout(pulling), { capture: true, passive: true })
