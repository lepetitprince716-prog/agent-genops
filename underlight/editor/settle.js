import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { fit, lay, layAgain, layInside, letGo, lookAgain, lookedElsewhere, trim } from './place.js'
import { expect, remember } from './places.js'
import { takeAll } from './own.js'
import { build, front, label, markOf, note, noted, sheets, tell } from './table.js'

const page = document.documentElement
const NODES_FILL_IN = 1500, SHOWN_AFTER = 7000, REST = 3, SLOTS_MEASURED = 12
document.head.appendChild(document.createElement('style')).textContent = ':root[data-ul-settling] :is([data-testid=transform-pane], .ul-developing, #graph-canvas) { visibility: hidden !important; }'
document.head.appendChild(document.createElement('style')).textContent = ':root[data-ul-kept] [data-testid=workflow-tab]:has([data-state=on], [data-state=active], [aria-selected=true], [aria-pressed=true]) [data-testid=workflow-dirty-indicator] { visibility: hidden; }'

const loading = new WeakSet(), theirs = new WeakMap()
let turn = 0, busy = 0, shown = false, cover = 0, opened = null, held = null

/** A page in the background draws no frames, and ComfyUI waits for us while it loads. */
const frame = () => new Promise(done => {
  const late = setTimeout(done, 100)
  requestAnimationFrame(() => (clearTimeout(late), done()))
})

function hide() {
  clearTimeout(cover)
  cover = setTimeout(show, SHOWN_AFTER)
  page.dataset.ulSettling = ''
}

function show() {
  clearTimeout(cover)
  delete page.dataset.ulSettling
}

/** Resolves when no sheet has moved or grown for a few frames. */
async function still(mine, least = 0) {
  let last = '', same = 0
  for (let frames = 0; (same < REST || frames < least) && frames < 90 && mine === turn; frames++) {
    await frame()
    const { scale, offset } = app.canvas.ds
    const now = [scale, ...offset, ...sheets().flatMap(({ node, element }) => [node.id, ...node.pos, element?.offsetWidth, element?.offsetHeight])].join()
    same = now === last ? same + 1 : 0
    last = now
  }
  return mine === turn
}

/** ComfyUI turns every slot of the type * into its real one shortly after loading, and would call that a change. */
async function filledIn(graph) {
  const open = () => [...graph.subgraphs.values()].some(inner => inner.nodes.some(node => [...node.inputs, ...node.outputs].some(slot => slot.type === '*')))
  for (const until = performance.now() + NODES_FILL_IN; open() && performance.now() < until;) await frame()
}

/** ComfyUI would roll the seed right after a run, and the sheet would no longer say what made its picture. The person can switch that on. */
function keepSeed(graph) {
  const nodes = [graph, ...graph.subgraphs.values()].flatMap(each => each.nodes)
  for (const its of nodes.flatMap(node => node.widgets ?? [])) if (its.name === 'control_after_generate') its.value = 'fixed'
}

/** The sheets of the level in front are laid for this window. */
function settle(first) {
  if (app.canvas.graph === front()) return lay({ anew: first })
  layInside(first)
}

async function arrive(why, first) {
  const mine = ++turn
  shown = true
  busy++
  if (why !== 'window') hide()
  try {
    // ComfyUI does not build a sheet that lies outside the view.
    if (first) fit()
    if (!await still(mine)) return false
    settle(first)
    await tell(why)
    if (!await still(mine)) return false
    settle(first)
    if (!await still(mine)) return false
    trim()
    label()
    dot()
    return true
  } finally {
    busy--
    if (mine === turn) show()
  }
}

/** ComfyUI has its note of the file already. Slots move by a hair when a level or a tab is drawn anew, so the note is taken again. */
async function comeBack(why, first) {
  const before = noted()
  if (await arrive(why, first) && await still(turn, SLOTS_MEASURED)) note(before)
}

/** ComfyUI puts a dot on every tab that is no file yet. A sheet of ours is kept on the desk, so there it only stands for a change. */
const dot = () => page.toggleAttribute('data-ul-kept', Boolean(markOf(front())) && app.extensionManager.workflow?.activeWorkflow?.isModified === false)

async function leave() {
  turn++
  show()
  dot()
  if (!shown) return
  shown = false
  letGo()
  await tell('left')
}

app.registerExtension({
  name: 'Underlight.Settle',
  beforeConfigureGraph(document, missing, { graph = front() } = {}) {
    if (!document?.extra?.underlight) return
    loading.add(graph)
    if (graph === front()) {
      const same = markOf(graph)?.sheet && markOf(graph).sheet === document.extra.underlight.sheet
      held = same && app.canvas.graph === graph && lookedElsewhere() ? { scale: app.canvas.ds.scale, offset: [...app.canvas.ds.offset] } : null
      hide()
    }
    expect(graph)
  },
  async afterConfigureGraph(missing, { graph = front() } = {}) {
    const inFront = graph === front()
    if (!markOf(graph)) return inFront ? leave() : undefined
    build(true)
    try {
      remember(graph)
      keepSeed(graph)
      await filledIn(graph)
      if (inFront) await arrive('open', true) && lookAgain(held)
    } finally {
      build(false)
      loading.delete(graph)
      opened = graph
      if (inFront) show()
      // Somebody was quicker than the file and is inside a sheet by now.
      if (inFront && markOf(graph) && app.canvas.graph !== graph && front() === graph) comeBack('level', true)
    }
  },
  onGraphLoadError() {
    loading.delete(front())
    show()
  },
  /** Also the only word of a tab one comes back to: ComfyUI keeps its sheets and loads nothing. */
  async afterLoadGraph() {
    const graph = front()
    if (!markOf(graph)) return leave()
    if (opened !== graph) return comeBack('tab')
    opened = null
    lookAgain(held)
    dot()
  },
  setup() {
    app.canvas.canvas.addEventListener('litegraph:set-graph', ({ detail: { newGraph, oldGraph } }) => {
      const graph = newGraph.rootGraph ?? newGraph
      if (!markOf(graph) || loading.has(graph)) return
      label()
      if (graph !== (oldGraph?.rootGraph ?? oldGraph)) return hide()
      // ComfyUI shows the new level in a view of its own a moment later. A view the person had there comes back, else the level is laid anew.
      const { scale, offset } = app.canvas.ds
      if (oldGraph) theirs.set(oldGraph, lookedElsewhere(oldGraph) ? { scale, offset: [...offset] } : null)
      const view = theirs.get(newGraph)
      comeBack('level', !view).then(() => view && app.canvas.graph === newGraph && lookAgain(view))
    })
    api.addEventListener('graphChanged', () => setTimeout(dot))
    // Our controls are made for the new nodes. Where somebody goes back to the old ones, the sheet is ComfyUI's until they return.
    app.ui.settings.addEventListener?.('Comfy.VueNodes.Enabled.change', () => setTimeout(async () => {
      const root = front()
      if (!markOf(root)) return
      if (app.extensionManager.setting.get('Comfy.VueNodes.Enabled')) return comeBack('tab', true)
      await leave()
      takeAll([root, ...root.subgraphs.values()].flatMap(({ nodes }) => nodes))
      app.canvas.setDirty(true, true)
    }))
    let due
    const again = () => {
      if (shown) layAgain()
      clearTimeout(due)
      due = setTimeout(() => (busy ? again() : shown && comeBack('window')), 150)
    }
    addEventListener('resize', again)
    document.addEventListener('load', ({ target }) => target.closest?.('.lg-node[data-ul-laid=picture]') && layAgain(), true)
    document.addEventListener('visibilitychange', () => document.hidden || again())
  },
})
