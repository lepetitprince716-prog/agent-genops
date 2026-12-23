import { markOf } from './table.js'

/** By graph: `file`, the places the file keeps, which are those for a wide window; `put`, where we laid the sheets for this one, if we did;
 *  `own`, what the person arranged; `beside`, whether we laid them for a window beside a chat. */
const kept = new WeakMap(), read = new WeakMap()
const boxOf = ({ pos, size }) => [pos[0], pos[1], size[0], size[1]]

/** The sheets of a level by their number, and inside a sheet the two panels at its ends. */
export const boxes = ({ nodes, inputNode, outputNode }) => new Map([...nodes.map(node => [String(node.id), boxOf(node)]), ...(inputNode ? [['in', boxOf(inputNode)], ['out', boxOf(outputNode)]] : [])])
export const keptOf = graph => kept.get(graph)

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
    if (data?.extra?.underlight) read.set(graph, boxes(data))
    return built?.call(this, data, ...rest)
  }
}

/** Called when it is built and before anything of it is moved. */
export function remember(root) {
  const { inside = {}, ...own } = markOf(root).places ?? {}
  for (const graph of [root, ...root.subgraphs.values()]) {
    const file = boxes(graph), said = graph === root ? own : inside[graph.id] ?? {}
    for (const [id, box] of (graph === root && read.get(root)) || []) if (file.has(id)) file.set(id, box)
    const slots = graph === root ? null : new Map([...graph.inputs, ...graph.outputs].filter(({ pos }) => pos).map(({ id, pos }) => [id, [pos[0], pos[1]]]))
    kept.set(graph, { file, slots, put: null, beside: false, own: { wide: said.wide ?? false, pane: said.pane ? new Map(Object.entries(said.pane)) : null }, pulled: false })
  }
}

/** Whether the person has moved, pulled, folded, added or taken away a sheet since we laid them. */
function arranged({ put, pulled }, graph) {
  if (!put) return false
  const now = boxes(graph)
  return graph.nodes.some(({ flags }) => flags?.collapsed) || now.size !== put.size || [...now].some(([id, box]) => !put.has(id) || box.some((value, side) => (side < 2 || pulled) && Math.abs(value - put.get(id)[side]) > 1))
}

export function takeNote(graph) {
  const its = kept.get(graph)
  if (!arranged(its, graph)) return its
  const now = boxes(graph)
  if (its.beside) its.own.pane = now
  else Object.assign(its, { file: now, own: { ...its.own, wide: true } })
  for (const [id, box] of now) if (!its.file.has(id)) its.file.set(id, box)
  return Object.assign(its, { put: now, pulled: false })
}

/** The file never learns for which window we laid it. What the person arranged beside a chat is kept apart from the wide places. */
function writeDown(root, data) {
  const places = {}, inside = {}
  for (const graph of [root, ...root.subgraphs.values()]) {
    if (!kept.has(graph)) continue
    const { file, own, put, slots } = takeNote(graph), its = graph === root ? data : data.definitions?.subgraphs?.find(({ id }) => id === graph.id)
    if (!its) continue
    if (put) restore(its, file)
    if (slots) restoreSlots(its, file, slots)
    const said = { ...(own.wide && graph === root ? { wide: true } : {}), ...(own.pane ? { pane: Object.fromEntries(own.pane) } : {}) }
    if (graph === root) Object.assign(places, said)
    else if (own.pane) inside[graph.id] = said
  }
  if (Object.keys(inside).length) places.inside = inside
  const mark = { ...data.extra.underlight }
  delete mark.places
  data.extra = { ...data.extra, underlight: Object.keys(places).length ? { ...mark, places } : mark }
}

function restore({ nodes, inputNode, outputNode }, file) {
  for (const node of nodes) {
    const box = file.get(String(node.id))
    if (box) [node.pos, node.size] = [box.slice(0, 2), box.slice(2)]
  }
  for (const [panel, box] of [[inputNode, file.get('in')], [outputNode, file.get('out')]]) if (panel?.bounding && box) panel.bounding = box
}

/** ComfyUI measures on the screen where the slots of a panel are and writes that into the file. As long as the panel lies where it was, so do they. */
function restoreSlots({ inputNode, outputNode, inputs, outputs }, file, slots) {
  for (const [panel, box, its] of [[inputNode, file.get('in'), inputs], [outputNode, file.get('out'), outputs]]) {
    if (!box || !panel?.bounding || Math.abs(panel.bounding[0] - box[0]) + Math.abs(panel.bounding[1] - box[1]) > 1) continue
    for (const slot of its ?? []) if (slots.has(slot.id)) slot.pos = [...slots.get(slot.id)]
  }
}
