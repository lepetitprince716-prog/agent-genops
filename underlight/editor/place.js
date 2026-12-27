import { app } from '/scripts/app.js'
import { fold } from './pane.js'
import { boxes, keptOf, takeNote } from './places.js'
import { HEAD, hang, inOrder, loosen, plan, shelves, widen } from './plan.js'
import { elementOf, front, markOf, paints, sheets } from './table.js'

const TITLE = 30, EDGE = 17, TABLE = { left: 73, top: 103, right: 17, bottom: 65 }
const FIELD = { least: 96, wants: 165, blank: 150 }, STOCK = '[data-part=widget-textarea] textarea'
const PICTURE = '[data-media-region] .image-preview, [data-media-region] .video-preview', SHOWN = '[data-media-region] :is(img, video), .ul-inlaid > img:not([hidden])'
const PANELS = '[data-subgraph-io-panel]', PREVIEW = 200, MARGIN = 26, USUAL = 1.46
/** Where the parts of a sheet lie, ComfyUI's two panels are away: what they say stands on the parts. */
const withPanels = () => !('ulParts' in document.documentElement.dataset)
const page = document.documentElement
document.head.appendChild(document.createElement('style')).textContent = `
.lg-node[data-ul-laid=picture] { min-height: 0; height: calc(var(--node-height) - var(--ul-more, 0px)); }
.lg-node[data-ul-laid=picture] :is([data-part=node-frame], [data-part=node-body]) { min-height: 0; }
.lg-node[data-ul-laid=picture] .image-preview { min-height: 0 !important; }
.lg-node[data-ul-laid] [data-part=widget-row]:has([data-ul-grows]) { min-height: 0 !important; }
.lg-node[data-ul-measured] { min-height: 0 !important; height: auto !important; }
.lg-node[data-ul-measured] .image-preview { min-height: 0 !important; }
.lg-node[data-ul-measured] [data-part=widget-row]:has(textarea, [data-ul-grows]) { height: auto !important; }
.lg-node[data-ul-measured] .image-preview > :first-child > * { display: none; }
.lg-node[data-ul-measured] ${STOCK} { min-height: ${FIELD.least}px; }`

const views = new WeakMap()

/** ComfyUI's bars come and go a moment after they are told to. */
const bars = new ResizeObserver(() => layAgain())
let watched = null

/** The part of the window where no bar of ComfyUI lies. */
function table(beside) {
  const gutter = document.querySelector('[data-testid=graph-canvas-gutter]'), free = gutter?.getBoundingClientRect(), view = document.querySelector('[data-testid=zoom-controls-button]')?.parentElement
  if (gutter && gutter !== watched) bars.disconnect(), bars.observe(watched = gutter)
  if (beside && free?.top === 0) return { left: 16, top: 44, right: innerWidth - 16, bottom: innerHeight - 16 }
  if (!free?.width || (free.top === 0 && !app.extensionManager.focusMode)) return { left: TABLE.left, top: TABLE.top, right: innerWidth - TABLE.right, bottom: innerHeight - TABLE.bottom }
  const bar = view?.checkVisibility() && view.getBoundingClientRect()
  // Below the bar ComfyUI shows its progress and small notes for a moment. The sheets do not move for them.
  const start = document.querySelector('[data-testid=actionbar-panel]')?.getBoundingClientRect(), top = start?.height && start.top < free.top ? Math.min(free.top, start.bottom + 4) : free.top
  return { left: free.left + EDGE - 8, top: top + EDGE - 4, right: free.right - EDGE + 8, bottom: (bar?.top > innerHeight / 2 ? bar.top - 4 : free.bottom) - EDGE }
}

/** The part of the window where sheets may lie. Inside, the opened sheet fills it and its parts keep a margin. */
export const roomFor = () => { const { left, top, right, bottom } = table(fold()); return { left: left - 6, top: top - 8, right: right + 6, bottom: bottom + 8 } }
function tableInside(beside) {
  const { left, top, right, bottom } = table(beside), edge = beside ? 10 : MARGIN
  return { left: left + edge, top: top + edge, right: right - edge, bottom: bottom - edge }
}

function look(box, room, scale) {
  const { ds, canvas, graph } = app.canvas, at = canvas.getBoundingClientRect(), [left, top, right, bottom] = box
  const middle = (from, to, low, high) => Math.max(from, (from + to - (high - low) * scale) / 2) / scale - low
  ds.scale = scale
  ds.offset = [middle(room.left - at.left, room.right - at.left, left, right), middle(room.top - at.top, room.bottom - at.top, top, bottom)]
  views.set(graph, { scale, offset: [...ds.offset] })
  app.canvas.setDirty(true, true)
}

/** Whether the person has zoomed or moved the table since we last did. */
export function lookedElsewhere(graph = app.canvas.graph) {
  const { ds } = app.canvas, view = views.get(graph)
  return Boolean(view) && [ds.scale - view.scale, ds.offset[0] - view.offset[0], ds.offset[1] - view.offset[1]].some(by => Math.abs(by) > 0.01)
}

/** ComfyUI chooses a view of its own at the end of loading. Ours is set again, or the one the person had on the same sheet. */
export function lookAgain(held) {
  const { ds, graph } = app.canvas, view = held ?? views.get(graph)
  if (!view) return
  ds.scale = view.scale
  ds.offset = [...view.offset]
  app.canvas.setDirty(true, true)
}

/** Everything of this level in view as it lies, at most at full size. */
export function fit() {
  const { graph } = app.canvas, all = [...graph.nodes, ...(withPanels() ? [graph.inputNode, graph.outputNode] : [])].filter(Boolean).map(({ pos, size }) => [pos[0], pos[1] - HEAD, pos[0] + size[0], pos[1] + size[1]])
  if (!graph.nodes.length) return
  const box = [0, 1, 2, 3].map(side => Math[side < 2 ? 'min' : 'max'](...all.map(each => each[side]))), room = (graph === front() ? table : tableInside)(fold())
  look(box, room, Math.min((room.right - room.left) / (box[2] - box[0]), (room.bottom - room.top) / (box[3] - box[1]), 1))
}

/** Called while a sheet has another width for a moment, by whoever sizes letters by it. Otherwise what a sheet needs would depend on how it lies now,
 *  and two ways to lay it could take turns for ever. */
export const sizing = new Set()

/** What a sheet needs at this width, asked of the page itself. */
function measure(element, wide, act) {
  const names = ['--node-width', '--node-height'], was = names.map(name => element.style.getPropertyValue(name))
  element.dataset.ulMeasured = ''
  element.style.setProperty(names[0], `${wide}px`)
  element.style.setProperty(names[1], '0px')
  sizing.forEach(size => size(element))
  try {
    return act()
  } finally {
    names.forEach((name, index) => element.style.setProperty(name, was[index]))
    delete element.dataset.ulMeasured
    sizing.forEach(size => size(element))
  }
}

const FIELDS = `${STOCK}, [data-ul-grows] :is(textarea, p)`
const needs = (element, width, field = FIELD.wants) => measure(element, width, () => {
    const more = [...element.querySelectorAll(FIELDS)].filter(field => field.checkVisibility()).map(each => Math.max(each.scrollHeight, each.matches(STOCK) ? field : 0) - each.clientHeight)
    const own = [...element.querySelectorAll('[data-ul-grows]')].map(field => Math.max(field.scrollHeight, field.querySelector('.ul-fresh') ? FIELD.blank : 0) - field.clientHeight)
    const least = element.offsetHeight + HEAD - TITLE + own.reduce((all, each) => all + each, 0)
    return { least, wants: least + more.reduce((all, each) => all + Math.max(each, 0), 0) }
  })

/** By how much a sheet is too narrow for its title between the margins, with the sign for what is under it. */
const cut = (element, width) => measure(element, width, () => {
  const title = element.querySelector('[data-part=node-title] .editable-text')?.parentElement
  return title ? title.scrollWidth + ('ulStack' in element.dataset ? 80 : 48) - width : 0
})

function words({ node, element, role }, column, wide) {
  const known = new Map(), at = width => known.get(width) ?? known.set(width, needs(element, width)).get(width)
  const field = [...element.querySelectorAll('.ul-fresh, ' + STOCK)].find(each => each.checkVisibility())
  return { id: String(node.id), kind: role === 'writes' ? 'writes' : 'words', column, wide, open: Boolean(field) && !field.value?.trim(), least: width => at(width).least, wants: width => at(width).wants }
}

/** The shape of the next picture, as far as the sheets tell. */
function wanted() {
  const [wide, high] = ['width', 'height'].map(name => front().nodes.flatMap(({ widgets }) => widgets ?? []).find(each => each.name === name)?.value)
  if (wide > 0 && high > 0) return wide / high
  // Nothing is said about it, so it will have the shape of the picture that goes in.
  const given = app.canvas.graph === front() && sheets().find(({ role, element }) => role === 'given' && element?.querySelector(SHOWN)?.naturalWidth)?.element.querySelector(SHOWN)
  return given ? given.naturalWidth / given.naturalHeight : 0
}

function picture({ element, node, role }, column, [, , wide, high]) {
  const shown = element.querySelector(SHOWN), [its, itsHigh] = [shown?.naturalWidth ?? shown?.videoWidth, shown?.naturalHeight ?? shown?.videoHeight]
  // The compiler makes the sheet 20 wider and 120 higher than the picture that is wanted.
  const ratio = its && itsHigh ? its / itsHigh : (role === 'gives' && wanted()) || Math.max(wide - 20, 100) / Math.max(high - 120, 100)
  const panel = shown?.parentElement ?? element.querySelector(PICTURE)
  return { id: String(node.id), kind: role, column, wide, ratio, ...measure(element, wide, () => ({ chrome: element.offsetHeight + HEAD - TITLE, inset: panel ? element.offsetWidth - panel.offsetWidth : 0 })) }
}

/** Lay the sheets of the outermost level for this window and bring them into view. Returns false when they are not to be touched. */
export function lay({ anew = false } = {}) {
  const graph = front(), beside = fold(), its = graph === app.canvas.graph && markOf(graph) && keptOf(graph)
  if (!its) return false
  takeNote(graph)
  const other = its.put && its.beside !== beside
  if (!anew && !other && lookedElsewhere()) return false
  its.beside = beside
  const theirs = beside ? its.own.pane : its.own.wide && its.file, all = sheets(), known = all.filter(({ node, element }) => element && node.properties?.underlight && !node.flags?.collapsed && its.file.has(String(node.id)))
  if (theirs) {
    lieAt(graph, theirs)
    its.put = boxes(graph)
    fit()
    return true
  }
  if (!known.length || known.length < all.filter(({ node }) => node.properties?.underlight).length) return its.put ? false : (fit(), true)
  const room = table(beside), lefts = [...new Set(known.map(({ node }) => its.file.get(String(node.id))[0]))].sort((one, other) => one - other)
  const columnOf = left => lefts.filter((each, index) => each <= left && (!index || each - lefts[index - 1] > 90)).length
  const wants = known.map(sheet => {
    const box = its.file.get(String(sheet.node.id)), column = columnOf(box[0])
    return sheet.role === 'gives' || sheet.role === 'given' ? picture(sheet, column, box) : words(sheet, column, box[2])
  }).sort((one, other) => one.column - other.column || its.file.get(one.id)[1] - its.file.get(other.id)[1])
  const { scale, boxes: laid } = plan(wants, { wide: room.right - room.left, high: room.bottom - room.top }, beside)
  for (const { node, element, role } of known) {
    const [left, top, wide, high] = laid.get(String(node.id))
    put(node, [left, top + HEAD, wide, high - HEAD])
    element.dataset.ulLaid = role === 'gives' || role === 'given' ? 'picture' : 'words'
  }
  const ends = [...laid.values()], right = Math.max(...ends.map(box => box[0] + box[2])), bottom = Math.max(...ends.map(box => box[1] + box[3]))
  Object.assign(its, { put: boxes(graph), shape: wanted() })
  watchPictures()
  look([Math.min(...ends.map(box => box[0])), 0, right, bottom], room, scale)
  return true
}

/** Beside a chat the parts of an opened sheet lie under each other. In a wide window they lie as the file has them. */
export function layInside(first) {
  const { graph } = app.canvas, beside = fold(), its = keptOf(graph)
  if (!its) return first || !lookedElsewhere() ? fit() : undefined
  takeNote(graph)
  const other = beside !== its.beside
  if (!first && !other && lookedElsewhere()) return
  const theirs = beside ? its.own.pane : (its.own.wide || withPanels()) && its.file, all = sheets(), panels = withPanels() ? [...document.querySelectorAll(PANELS)] : null
  its.beside = beside
  if (theirs) {
    if (other && (its.put || theirs !== its.file)) lieAt(graph, theirs)
    its.put = beside ? boxes(graph) : null
    return fit()
  }
  if (all.some(({ element, node }) => !element || node.flags?.collapsed) || (panels && panels.length !== 2)) return fit()
  if (!beside) return hangUp(graph, its, all)
  const { ds, canvas } = app.canvas, at = canvas.getBoundingClientRect(), room = tableInside(true), box = id => its.file.get(id)
  // A panel is drawn somewhat above or below the place ComfyUI keeps for it.
  const panel = (id, element, node) => ({ id, least: () => element.offsetHeight + HEAD - TITLE, off: node.pos[1] - (element.getBoundingClientRect().top - at.top) / ds.scale + ds.offset[1] })
  const [entry, exit] = panels ? [panel('in', panels[0], graph.inputNode), panel('out', panels[1], graph.outputNode)] : []
  const elements = new Map(all.map(({ node, element }) => [String(node.id), element])), inFile = [...elements.keys()].sort((one, other) => box(one)[0] - box(other)[0] || box(one)[1] - box(other)[1])
  const parts = inOrder(inFile, [...graph.links.values()].map(link => [String(link.origin_id), String(link.target_id)])).map(id => {
    const element = elements.get(id), preview = element.querySelector('[data-media-region]') ? PREVIEW : 0
    return { id, least: wide => (pictureOn(element, wide) || preview) + needs(element, wide).least }
  })
  const laid = shelves([entry, ...parts, exit].filter(Boolean), { wide: room.right - room.left, high: room.bottom - room.top })
  if (!laid) return fit()
  for (const { node, element } of all) {
    const [left, top, wide, high] = laid.boxes.get(String(node.id))
    put(node, [left, top + HEAD, wide, high - HEAD])
    element.dataset.ulLaid = 'words'
  }
  for (const { id, off } of panels ? [entry, exit] : []) {
    const [left, top] = laid.boxes.get(id)
    graph[id === 'in' ? 'inputNode' : 'outputNode'].pos = [left, Math.round(top + HEAD - TITLE + off)]
  }
  its.put = boxes(graph)
  const ends = [...laid.boxes.values()]
  look([0, 0, Math.max(...ends.map(([left, , wide]) => left + wide)), Math.max(...ends.map(([, top, , high]) => top + high))], room, laid.scale)
}

/** How much of a part is picture: one that is there, or the paper one will come to. */
function pictureOn(element, wide) {
  const paper = element.querySelector('.ul-blank'), face = paper?.querySelector('img:not([hidden]), video:not([hidden])'), [its = 0, high = 0] = [face?.naturalWidth ?? face?.videoWidth, face?.naturalHeight ?? face?.videoHeight]
  return paper ? wide / (its && high ? its / high : wanted() || USUAL) : 0
}

function hangUp(graph, its, all) {
  const outer = ([left, top, wide, high]) => [left, top - HEAD, wide, high + HEAD], ours = new Map(all.map(({ node }) => [String(node.id), outer(its.file.get(String(node.id)))]))
  const room = tableInside(false), lefts = [...ours.values()].map(([left]) => left), across = Math.max(...[...ours.values()].map(([left, , wide]) => left + wide)) - Math.min(...lefts)
  const file = loosen(ours, new Map(all.map(({ node, element }) => [String(node.id), cut(element, ours.get(String(node.id))[2])])), room.right - room.left - across, [String(all.find(({ role }) => role === 'gives')?.node.id), 360])
  const asked = new Map(all.map(({ node, element }) => [node, { ...needs(element, file.get(String(node.id))[2], 0), paper: pictureOn(element, file.get(String(node.id))[2]) }]))
  const hung = words => hang(file, new Map(all.map(({ node, role }) => {
    const id = String(node.id), high = file.get(id)[3], { least, wants, paper } = asked.get(node), all = Math.max(least, words ? wants : Math.min(wants, high)) + paper
    // A picture that went in is there to be recognised, and leaves the room to the others.
    return [id, role === 'gives' || paints(node) || (words && !paper) ? all : Math.max(Math.min(all, high), least)]
  })))
  // All words are shown as long as everything stays in view at full size.
  const whole = hung(true), ends = [...whole.values()]
  const laid = Math.max(...ends.map(([, top, , high]) => top + high)) - Math.min(...ends.map(([, top]) => top)) <= room.bottom - room.top ? whole : hung(false)
  stretch(laid, all, asked, room)
  for (const { node, element } of all) {
    const [left, top, wide, high] = laid.get(String(node.id))
    put(node, [left, top + HEAD, wide, high - HEAD])
    element.dataset.ulLaid = 'words'
  }
  its.put = boxes(graph)
  fit()
}

/** The sheet the picture leaves by takes the room at its right, as long as everything is seen as large as now. */
function stretch(laid, all, asked, room) {
  const node = all.find(({ role }) => role === 'gives')?.node, id = String(node?.id), box = laid.get(id), { least, paper } = asked.get(node) ?? {}
  if (!box || !paper || [...laid.values()].some(each => each !== box && each[0] + each[2] > box[0])) return
  const [low, up] = [0, 1].map(side => Math.min(...[...laid.values()].map(each => each[side]))), [wide, high] = [0, 1].map(side => Math.max(...[...laid.values()].map(each => each[side] + each[side + 2])))
  const free = { wide: room.right - room.left, high: room.bottom - room.top }, scale = Math.min(free.wide / (wide - low), free.high / (high - up), 1)
  const [left, top, ...size] = widen([box[0] - low, box[1] - up, box[2], box[3]], { ratio: box[2] / paper, chrome: least }, { wide: free.wide / scale, high: free.high / scale })
  laid.set(id, [left + low, top + up, ...size])
}

function lieAt(graph, places) {
  for (const node of graph.nodes) put(node, places.get(String(node.id)))
  if (places.has('in')) graph.inputNode.pos = places.get('in').slice(0, 2)
  if (places.has('out')) graph.outputNode.pos = places.get('out').slice(0, 2)
}

function put(node, box) {
  if (!box || [...node.pos, ...node.size].every((value, side) => value === box[side])) return
  node.pos = box.slice(0, 2)
  node.setSize(box.slice(2))
}

/** ComfyUI adds 232 px to a sheet that has a picture and a control of ours. What it adds is taken off again. */
export function trim() {
  for (const { node, element } of sheets()) {
    if (element?.dataset.ulLaid !== 'picture') continue
    const more = parseFloat(element.style.getPropertyValue('--node-height')) - node.size[1] - TITLE, now = more > 1 ? `${more}px` : ''
    if (element.style.getPropertyValue('--ul-more') !== now) element.style.setProperty('--ul-more', now)
  }
}

/** ComfyUI gives a sheet with a picture more height a while after a control came onto it, and then nobody lays it again. */
const AGAIN = 6, WITHIN = 3000
let tries = [], pictures = new Map(), later = 0
const isHigher = ({ target }) => target.isConnected && target.offsetHeight > pictures.get(target) + 2
const grown = new ResizeObserver(all => {
  const now = performance.now()
  if (!all.some(isHigher)) return
  tries = tries.filter(at => now - at < WITHIN)
  clearTimeout(later)
  if (tries.push(now) <= AGAIN) layAgain()
  // On a busy computer all turns can be over before the sheet has its last height.
  else later = setTimeout(layAgain, WITHIN)
})
/** The 232 px come and go when they like, also while nobody may lay the sheets. */
const told = new MutationObserver(trim)
function watchPictures() {
  grown.disconnect()
  told.disconnect()
  pictures = new Map(sheets().filter(({ element }) => element?.dataset.ulLaid === 'picture').map(({ node, element }) => [element, node.size[1] + TITLE]))
  for (const element of pictures.keys()) grown.observe(element), told.observe(element, { attributes: true, attributeFilter: ['style'] })
}

let due = 0
/** Something on a sheet has another size now, or the window has: lay them again with the next frame. */
export function layAgain() {
  cancelAnimationFrame(due)
  due = requestAnimationFrame(() => {
    if ('ulSettling' in page.dataset) return layAgain()
    if (!markOf(front())) return
    if (app.canvas.graph !== front()) return layInside(false)
    if (!lay()) return
    due = requestAnimationFrame(trim)
  })
}

export function letGo() {
  clearTimeout(later)
  grown.disconnect()
  told.disconnect()
  page.querySelectorAll('.lg-node[data-ul-laid]').forEach(element => {
    delete element.dataset.ulLaid
    element.style.removeProperty('--ul-more')
  })
}

for (const event of ['click', 'input']) {
  document.addEventListener(event, () => setTimeout(() => {
    const its = keptOf(front())
    if (its?.put && its.shape !== undefined && its.shape !== wanted()) layAgain()
  }, 60), true)
}

document.addEventListener('pointerdown', ({ target }) => {
  const its = markOf(front()) && keptOf(app.canvas.graph)
  if (!its || !target.closest?.('.lg-node') || !getComputedStyle(target).cursor.endsWith('-resize')) return
  its.pulled = true
  const graph = app.canvas.graph
  addEventListener('pointerup', () => setTimeout(() => {
    if (keptOf(graph) !== its) return
    takeNote(graph)
    its.pulled = false
  }, 60), { capture: true, once: true })
}, true)
