import { app } from '/scripts/app.js'

// The parts of a node that the look is hung on. An older page of ComfyUI has none of them, and half of the look would be missing.
const PARTS = ['node-frame', 'node-title']
const NODE = '.lg-node[data-node-id]', SOON = 40, SURE = 10

let known, again = null
document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('./plain.css', import.meta.url) }))

/** Whether this page of ComfyUI can carry the whole look. Without it a sheet appears in ComfyUI's own look and works the same. `act` runs once a first node tells more than an empty table could. */
export async function canWear(ours, act) {
  if (!window.LiteGraph || !app.canvas?.default_connection_color_byType || !app.canvas.constructor.link_type_colors || !app.extensionManager.colorPalette?.loadColorPalette) known = false
  for (let tries = 0, bare = 0; known === undefined && tries < SOON && app.graph?.nodes.length && (ours || window.LiteGraph.vueNodesMode); tries++) {
    if (document.querySelector(NODE)?.offsetWidth) {
      if (PARTS.every(part => document.querySelector(`${NODE} [data-part=${part}]`))) known = true
      else if (++bare > SURE) known = false
    }
    if (known === undefined) await new Promise(done => setTimeout(done, 50))
  }
  if (known === undefined) again = act
  return known ?? !(ours && app.graph?.nodes.length)
}

app.registerExtension({
  name: 'Underlight.Plain',
  nodeCreated() {
    if (again) setTimeout(again)
    again = null
  },
})
