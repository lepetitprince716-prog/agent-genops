import { app } from '/scripts/app.js'
import { fit } from './place.js'
import { build, front, label, markOf, note, noted, sheets, tell } from './table.js'

const page = document.documentElement
const NODES_FILL_IN = 1500, SHOWN_AFTER = 3000, REST = 3, SLOTS_MEASURED = 12
document.head.appendChild(document.createElement('style')).textContent = ':root[data-ul-settling] :is([data-testid=transform-pane], #graph-canvas) { visibility: hidden !important; }'

const loading = new WeakSet(), fresh = new WeakSet(), seen = new WeakSet()
let turn = 0, busy = 0, shown = false, cover = 0, opened = null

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

async function arrive(why, first) {
  const mine = ++turn
  shown = true
  busy++
  if (why !== 'window') hide()
  try {
    if (!await still(mine)) return false
    if (first) fit()
    await tell(why)
    if (!await still(mine)) return false
    if (first) fit()
    label()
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

async function leave() {
  turn++
  show()
  if (!shown) return
  shown = false
  await tell('left')
}

app.registerExtension({
  name: 'Underlight.Settle',
  beforeConfigureGraph(document, missing, { graph = front() } = {}) {
    if (!document?.extra?.underlight) return
    loading.add(graph)
    if (!document.extra.ds) fresh.add(graph)
    if (graph === front()) hide()
  },
  async afterConfigureGraph(missing, { graph = front() } = {}) {
    const inFront = graph === front()
    if (!markOf(graph)) return inFront ? leave() : undefined
    build(true)
    try {
      keepSeed(graph)
      await filledIn(graph)
      if (inFront) await arrive('open', fresh.has(graph))
    } finally {
      build(false)
      loading.delete(graph)
      opened = graph
      if (inFront) show()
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
    if (fresh.delete(graph)) fit()
  },
  setup() {
    app.canvas.canvas.addEventListener('litegraph:set-graph', ({ detail: { newGraph, oldGraph } }) => {
      const graph = newGraph.rootGraph ?? newGraph
      if (!markOf(graph) || loading.has(graph)) return
      label()
      if (graph !== (oldGraph?.rootGraph ?? oldGraph)) return hide()
      const first = newGraph !== graph && !seen.has(newGraph)
      seen.add(newGraph)
      comeBack('level', first)
    })
    let due
    const again = () => {
      clearTimeout(due)
      due = setTimeout(() => (busy ? again() : shown && comeBack('window')), 150)
    }
    addEventListener('resize', again)
    document.addEventListener('visibilitychange', () => document.hidden || again())
  },
})
