import { app } from '/scripts/app.js'

/** Everything in view, clear of the menu on the left and the bars at the top. */
export function fit() {
  const { ds, canvas, graph } = app.canvas
  const boxes = [...graph.nodes, graph.inputNode, graph.outputNode].filter(Boolean)
  if (!graph.nodes.length) return
  const edge = (side, far = 0) => boxes.map(({ pos, size }) => pos[side] + far * size[side])
  const left = Math.min(...edge(0)), top = Math.min(...edge(1)) - 50, right = Math.max(...edge(0, 1)), bottom = Math.max(...edge(1, 1))
  const room = canvas.getBoundingClientRect(), menu = 84, margin = 34, bars = 110
  const wide = room.width - menu - margin, high = room.height - bars - 40
  ds.scale = Math.min(wide / (right - left), high / (bottom - top), 1.4)
  ds.offset = [(menu + (wide - (right - left) * ds.scale) / 2) / ds.scale - left, (bars + (high - (bottom - top) * ds.scale) / 2) / ds.scale - top]
  app.canvas.setDirty(true, true)
}
