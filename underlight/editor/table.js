import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'

export const markOf = graph => (graph?.rootGraph ?? graph)?.extra?.underlight
export const front = () => app.canvas?.graph?.rootGraph ?? app.canvas?.graph
/** Whether this is the inner graph of a sheet and not the outermost one. */
export const isInner = graph => graph?.isRootGraph === false
export const elementOf = node => document.querySelector(`[data-testid=transform-pane] .lg-node[data-node-id="${node.id}"]`)

/** The node that stands for this inner graph, one level up. */
export function hostOf(graph) {
  const root = graph?.rootGraph ?? graph
  return root && [root, ...root.subgraphs.values()].flatMap(({ nodes }) => nodes).find(({ subgraph }) => subgraph === graph)
}

const MAKES = /^(Save|Preview)(Image|Video|Animated|WEBM|Audio)/
const TAKES = /^Load(Image|Video|Audio)/

/** The picture a sheet of ours is given by name, `folder/a.png [output]`. ComfyUI shows only that name. */
export const named = node => (node.type === 'UnderlightExample' && node.widgets?.find(({ name }) => name === 'picture')?.value?.trim()) || ''

/** A card of one part stands on the table under the name of that part. */
function cardOf(node) {
  const cards = markOf(node.graph)?.recipe?.cards ?? {}, name = node.properties?.underlight
  return cards[name] ?? Object.values(cards).find(({ parts }) => parts?.length === 1 && parts[0] === name)
}

/** Where the prompt has a field, only the sheet with that one is written on. Other long fields hold what the card fills in. */
const isWritten = ({ show }, node) => markOf(node.graph)?.recipe?.bind?.prompt ? show.some(({ control }) => control === 'prompt') : node.widgets?.some(({ type }) => type === 'customtext')

/** What a sheet is for. A card of the recipe may say it itself with "role". */
function roleOf(node) {
  const card = node.subgraph || !isInner(node.graph) ? cardOf(node) : null
  if (card?.role) return card.role
  if (card?.picture || MAKES.test(node.type)) return 'gives'
  if (isLast(node)) return 'gives'
  if (card?.show && isWritten(card, node)) return 'writes'
  if (TAKES.test(node.type) || named(node)) return 'given'
  return card?.show?.length ? 'numbers' : 'step'
}

/** Inside, the sheet the picture leaves by. */
function isLast({ id, graph }) {
  return isInner(graph) && graph.nodes.some(({ subgraph }) => subgraph) && graph.outputs.some(({ type, linkIds }) => /IMAGE|VIDEO/.test(type) && linkIds.some(link => graph.String(links.get(link)?.origin_id) === String(id)))
}

/** Inside, whether this sheet is one a picture grows on. */
export const paints = ({ graph, subgraph }) => Boolean(subgraph && isInner(graph)) && subgraph.nodes.some(({ type }) => /^(KSampler(Advanced)?$|SamplerCustom)/.test(type))

/** The sheets of the level in front: `[{ node, element, role }]`, or none when the file is not ours. */
export function sheets() {
  if (!markOf(front())) return []
  return app.canvas.graph.nodes.map(node => ({ node, element: elementOf(node), role: roleOf(node) }))
}

/** The sheet of the level in front in which the node with this path (`2:2105:2021`) works. */
export function sheetAt(path) {
  const down = String(path).split(':')
  for (let graph = front(); graph && down.length; graph = graph.getNodeById(down.shift())?.subgraph) {
    if (graph === app.canvas.graph) return sheets().find(({ node }) => String(node.id) === down[0])
  }
}

const acts = new Set()
let told = false, building = false

/** `act(sheets, why)` is called when all sheets have come to rest, while nobody sees them yet, and may add to them or return a promise.
 *  `why` is open, tab, level or window. When our sheet leaves the front it is called once more with no sheets and `why` left. */
export function standing(act) {
  acts.add(act)
  if (told) call(act, 'open')
  return () => acts.delete(act)
}

async function call(act, why) {
  try {
    await act(sheets(), why)
  } catch (error) {
    console.error('Underlight', error)
  }
}

export async function tell(why) {
  told = why !== 'left'
  label()
  for (const act of [...acts]) await call(act, why)
}

const page = document.documentElement
/** Writes on the page which sheet is for what, and whether one is inside. */
export function label() {
  const all = new Map(sheets().map(({ element, role }) => [element, role]))
  // ComfyUI takes the element of one file for the node of the same number in the next.
  for (const element of document.querySelectorAll('[data-ul-role]')) if (!all.has(element)) delete element.dataset.ulRole
  for (const [element, role] of all) if (element) element.dataset.ulRole = role
  const inner = isInner(app.canvas.graph) && markOf(front())
  if (inner) page.dataset.ulInside = app.canvas.graph.name
  else delete page.dataset.ulInside
  page.toggleAttribute('data-ul-parts', Boolean(inner && app.canvas.graph.nodes.some(node => node.subgraph)))
}

const tab = () => app.extensionManager?.workflow?.activeWorkflow

/** While ComfyUI builds a file, the tab it knows is still the one before. Whatever changes then is part of the file's first state anyway. */
export const build = on => { building = on }

/** Whether the file in front is as it was saved, with everything the person did until now. Null when nobody can tell. */
export function noted() {
  const its = tab()
  if (building || !markOf(front()) || !its?.changeTracker || (its.graph && its.graph !== front())) return null
  its.changeTracker.captureCanvasState?.()
  return { tab: its, clean: !its.isModified }
}

/** Take the file as it is now for the one ComfyUI compares with. A file the person had changed stays changed, and their undo steps stay. */
export function note(before) {
  const tracker = before?.tab.changeTracker
  if (!tracker?.reset || before.tab !== tab() || (before.tab.graph && before.tab.graph !== front())) return
  const now = JSON.parse(JSON.stringify(front().serialize()))
  if (before.clean && !before.tab.isModified) tracker.reset(now)
  else tracker.activeState = now
  if (before.tab.isTemporary || before.tab.isModified) api.dispatchCustomEvent('graphChanged', now)
}

/** Run `act`, a change of ours that must neither mark the file nor become an undo step. What it changes later than at once is not covered. */
export function quietly(act) {
  const before = noted()
  try {
    return act()
  } finally {
    note(before)
  }
}
