import { app } from '/scripts/app.js'
import { fold } from './pane.js'
import { HEAD, plan } from './plan.js'
import { elementOf, front, markOf, sheets } from './table.js'

const TITLE = 30, EDGE = 17, TABLE = { left: 73, top: 103, right: 17, bottom: 65 }
const FIELD = { least: 96, wants: 165 }
const PICTURE = '[data-media-region] .image-preview, [data-media-region] .video-preview', SHOWN = '[data-media-region] :is(img, video)'
const page = document.documentElement
document.head.appendChild(document.createElement('style')).textContent = `
.lg-node[data-ul-laid=picture] { min-height: 0; height: calc(var(--node-height) - var(--ul-more, 0px)); }
.lg-node[data-ul-laid=picture] :is([data-part=node-frame], [data-part=node-body]) { min-height: 0; }
.lg-node[data-ul-laid=picture] .image-preview { min-height: 0 !important; }
.lg-node[data-ul-measured] { min-height: 0 !important; height: auto !important; }
.lg-node[data-ul-measured] .image-preview { min-height: 0 !important; }
.lg-node[data-ul-measured] [data-part=widget-row]:has(textarea, [data-ul-grows]) { height: auto !important; }
.lg-node[data-ul-measured] .image-preview > :first-child > * { display: none; }
.lg-node[data-ul-measured] textarea { min-height: ${FIELD.least}px; }`

/** By graph: `file`, the places the file keeps, which are those for a wide window; `put`, where we laid the sheets for this one; `own`, what the person arranged. */
const kept = new WeakMap(), read = new WeakMap(), views = new WeakMap()
const boxOf = ({ pos, size }) => [pos[0], pos[1], size[0], size[1]].map(Math.round)
const boxes = nodes => new Map(nodes.map(node => [String(node.id), boxOf(node)]))

/** Called before a file of ours is built. ComfyUI makes a sheet that waits for its picture as low as it can while it builds, so the places are read from the file itself. */
export function expect(graph) {
  kept.delete(graph)
  if (graph.onSerialize?.underlight) return
  const before = graph.onSerialize, built = graph.onConfigure
  graph.onSerialize = Object.assign(function (data) {
    before?.call(this, data)
    if (kept.has(graph) && markOf(graph)) writeDown(graph, data)
  }, { underlight: true })
  graph.onConfigure = function (data, ...rest) {
    if (data?.extra?.underlight) read.set(graph, boxes(data.nodes))
    return built?.call(this, data, ...rest)
  }
}

/** Called when it is built and before anything of it is moved. */
export function remember(graph) {
  const own = markOf(graph).places ?? {}, file = boxes(graph.nodes)
  for (const [id, box] of read.get(graph) ?? []) if (file.has(id)) file.set(id, box)
  kept.set(graph, { file, put: null, beside: false, own: { wide: own.wide ?? false, pane: own.pane ? new Map(Object.entries(own.pane)) : null }, pulled: false })
}

/** Whether the person has moved, pulled, added or taken away a sheet since we laid them. */
function arranged({ put, pulled }, graph) {
  if (!put) return false
  const now = boxes(graph.nodes)
  return graph.nodes.some(({ flags }) => flags?.collapsed) || now.size !== put.size || [...now].some(([id, box]) => !put.has(id) || box.some((value, side) => (side < 2 || pulled) && Math.abs(value - put.get(id)[side]) > 1))
}

function takeNote(graph) {
  const its = kept.get(graph)
  if (!arranged(its, graph)) return its
  const now = boxes(graph.nodes)
  if (its.beside) its.own.pane = now
  else Object.assign(its, { file: now, own: { ...its.own, wide: true } })
  for (const [id, box] of now) if (!its.file.has(id)) its.file.set(id, box)
  return Object.assign(its, { put: now, pulled: false })
}

/** The file never learns for which window we laid it. What the person arranged beside a chat is kept apart from the wide places. */
function writeDown(graph, data) {
  const { file, own } = takeNote(graph)
  for (const node of data.nodes) {
    const box = file.get(String(node.id))
    if (box) [node.pos, node.size] = [box.slice(0, 2), box.slice(2)]
  }
  const { places, ...mark } = data.extra.underlight
  const now = { ...(own.wide ? { wide: true } : {}), ...(own.pane ? { pane: Object.fromEntries(own.pane) } : {}) }
  data.extra = { ...data.extra, underlight: Object.keys(now).length ? { ...mark, places: now } : mark }
}

/** The part of the window where no bar of ComfyUI lies. */
function table(beside) {
  const rect = what => document.querySelector(what)?.getBoundingClientRect()
  const free = rect('[data-testid=graph-canvas-gutter]'), view = document.querySelector('[data-testid=zoom-controls-button]')?.parentElement
  if (beside && free?.top === 0) return { left: 16, top: 44, right: innerWidth - 16, bottom: innerHeight - 16 }
  if (!free?.width) return { left: TABLE.left, top: TABLE.top, right: innerWidth - TABLE.right, bottom: innerHeight - TABLE.bottom }
  const bar = view?.checkVisibility() && view.getBoundingClientRect()
  return { left: free.left + EDGE - 8, top: free.top + EDGE - 4, right: free.right - EDGE + 8, bottom: (bar?.top > innerHeight / 2 ? bar.top - 4 : free.bottom) - EDGE }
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
export function lookedElsewhere() {
  const { ds, graph } = app.canvas, view = views.get(graph)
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
  const { graph } = app.canvas, all = [...graph.nodes, graph.inputNode, graph.outputNode].filter(Boolean).map(({ pos, size }) => [pos[0], pos[1] - HEAD, pos[0] + size[0], pos[1] + size[1]])
  if (!graph.nodes.length) return
  const box = [0, 1, 2, 3].map(side => Math[side < 2 ? 'min' : 'max'](...all.map(each => each[side]))), room = table(fold())
  look(box, room, Math.min((room.right - room.left) / (box[2] - box[0]), (room.bottom - room.top) / (box[3] - box[1]), 1))
}

/** What a sheet needs at this width, asked of the page itself. */
function measure(element, wide, act) {
  const names = ['--node-width', '--node-height'], was = names.map(name => element.style.getPropertyValue(name))
  element.dataset.ulMeasured = ''
  element.style.setProperty(names[0], `${wide}px`)
  element.style.setProperty(names[1], '0px')
  try {
    return act()
  } finally {
    names.forEach((name, index) => element.style.setProperty(name, was[index]))
    delete element.dataset.ulMeasured
  }
}

const FIELDS = 'textarea, [data-ul-grows]'
function words({ node, element, role }, column, wide) {
  const known = new Map(), at = width => known.get(width) ?? known.set(width, measure(element, width, () => {
    const more = [...element.querySelectorAll(FIELDS)].filter(field => field.checkVisibility()).map(field => Math.max(field.scrollHeight, field.matches('textarea') ? FIELD.wants : 0) - field.clientHeight)
    const least = element.offsetHeight + HEAD - TITLE
    return { least, wants: least + more.reduce((all, each) => all + Math.max(each, 0), 0) }
  })).get(width)
  const field = [...element.querySelectorAll('textarea')].find(each => each.checkVisibility())
  return { id: String(node.id), kind: role === 'writes' ? 'writes' : 'words', column, wide, open: Boolean(field) && !field.value.trim(), least: width => at(width).least, wants: width => at(width).wants }
}

function picture({ element, node, role }, column, [, , wide, high]) {
  const shown = element.querySelector(SHOWN), [its, itsHigh] = [shown?.naturalWidth ?? shown?.videoWidth, shown?.naturalHeight ?? shown?.videoHeight]
  // The compiler makes the sheet 20 wider and 120 higher than the picture that is wanted.
  const ratio = its && itsHigh ? its / itsHigh : Math.max(wide - 20, 100) / Math.max(high - 120, 100)
  const panel = shown?.parentElement ?? element.querySelector(PICTURE)
  return { id: String(node.id), kind: role, column, wide, ratio, ...measure(element, wide, () => ({ chrome: element.offsetHeight + HEAD - TITLE, inset: panel ? element.offsetWidth - panel.offsetWidth : 0 })) }
}

/** Lay the sheets of the outermost level for this window and bring them into view. Returns false when they are not to be touched. */
export function lay({ anew = false } = {}) {
  const graph = front(), beside = fold(), its = graph === app.canvas.graph && markOf(graph) && kept.get(graph)
  if (!its) return false
  takeNote(graph)
  const other = its.put && its.beside !== beside
  if (!anew && !other && lookedElsewhere()) return false
  its.beside = beside
  const theirs = beside ? its.own.pane : its.own.wide && its.file, all = sheets(), known = all.filter(({ node, element }) => element && node.properties?.underlight && !node.flags?.collapsed && its.file.has(String(node.id)))
  if (theirs) {
    for (const { node } of all) put(node, theirs.get(String(node.id)))
    its.put = boxes(graph.nodes)
    fit()
    return true
  }
  if (!known.length || known.length < all.filter(({ node }) => node.properties?.underlight).length) return its.put ? false : (fit(), true)
  const room = table(beside), lefts = [...new Set(known.map(({ node }) => its.file.get(String(node.id))[0]))].sort((one, other) => one - other)
  const columnOf = left => lefts.filter((each, index) => each <= left && (!index || each - lefts[index - 1] > 90)).length
  const wanted = known.map(sheet => {
    const box = its.file.get(String(sheet.node.id)), column = columnOf(box[0])
    return sheet.role === 'gives' || sheet.role === 'given' ? picture(sheet, column, box) : words(sheet, column, box[2])
  }).sort((one, other) => one.column - other.column || its.file.get(one.id)[1] - its.file.get(other.id)[1])
  const { scale, boxes: laid } = plan(wanted, { wide: room.right - room.left, high: room.bottom - room.top }, beside)
  for (const { node, element, role } of known) {
    const [left, top, wide, high] = laid.get(String(node.id))
    put(node, [left, top + HEAD, wide, high - HEAD])
    element.dataset.ulLaid = role === 'gives' || role === 'given' ? 'picture' : 'words'
  }
  const ends = [...laid.values()], right = Math.max(...ends.map(box => box[0] + box[2])), bottom = Math.max(...ends.map(box => box[1] + box[3]))
  its.put = boxes(graph.nodes)
  look([Math.min(...ends.map(box => box[0])), 0, right, bottom], room, scale)
  return true
}

function put(node, box) {
  if (!box || boxOf(node).every((value, side) => value === box[side])) return
  node.pos = box.slice(0, 2)
  node.setSize(box.slice(2))
}

/** ComfyUI adds 232 px to a sheet that has a picture and a control of ours. What it adds is taken off again. */
export function trim() {
  for (const { node, element } of sheets()) {
    if (element?.dataset.ulLaid !== 'picture') continue
    const more = parseFloat(element.style.getPropertyValue('--node-height')) - node.size[1] - TITLE
    if (more > 1) element.style.setProperty('--ul-more', `${more}px`)
    else element.style.removeProperty('--ul-more')
  }
}

let due = 0
/** Something on a sheet has another size now, or the window has: lay them again with the next frame. */
export function layAgain() {
  cancelAnimationFrame(due)
  due = requestAnimationFrame(() => {
    if ('ulSettling' in page.dataset) return layAgain()
    if (!markOf(front()) || app.canvas.graph !== front() || !lay()) return
    due = requestAnimationFrame(trim)
  })
}

export function letGo() {
  page.querySelectorAll('.lg-node[data-ul-laid]').forEach(element => delete element.dataset.ulLaid)
}

document.addEventListener('pointerdown', ({ target }) => {
  const its = kept.get(front())
  if (its && target.closest?.('.lg-node') && getComputedStyle(target).cursor.endsWith('-resize')) its.pulled = true
}, true)
