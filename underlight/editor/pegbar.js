import { app } from '/scripts/app.js'
import { SKINS } from './skins.js'
import { toPalette, toVars } from './palette.js'
import { pencil } from './pencil.js'
import { skinFromPicture } from './from_picture.js'

const url = new URL('./skin.css', import.meta.url)
document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: url }))

export function paint(skin) {
  const root = document.documentElement
  root.dataset.pegbar = skin.id
  for (const [k, v] of Object.entries(toVars(skin))) root.style.setProperty(k, v)
}

export function drawLinks(skin) {
  const colors = toPalette(skin).colors.node_slot
  const lines = Object.fromEntries(Object.entries(colors).map(([type, color]) => [type, pencil(color)]))
  const canvas = app.canvas
  Object.assign(canvas.constructor.link_type_colors, lines)
  canvas.default_link_color = skin.soft
  canvas.connections_width = 3.4
  canvas.render_connections_border = false
  canvas.linkMarkerShape = 0
  canvas.setDirty(true, true)
}

app.registerExtension({
  name: 'pegbar.skin',
  async setup() {
    const set = app.extensionManager.setting
    const want = new URLSearchParams(location.search).get('skin')
    if (!want) return
    if (want === 'stock') {
      await set.set('Comfy.ColorPalette', 'dark')
      await set.set('Comfy.VueNodes.Enabled', false)
      await set.set('Comfy.Graph.LinkMarkers', 1)
      return
    }
    const from = new URLSearchParams(location.search).get('from'), dark = new URLSearchParams(location.search).has('dark')
    const all = { ...SKINS }
    if (from) {
      const img = new Image()
      img.src = `/view?filename=${encodeURIComponent(from)}&type=input`
      await img.decode()
      all[want] = skinFromPicture(img, { id: want, dark })
    }
    const skin = all[want]
    const mine = Object.fromEntries(Object.values(all).map(s => { const p = toPalette(s); return [p.id, p] }))
    await set.set('Comfy.CustomColorPalettes', { ...(set.get('Comfy.CustomColorPalettes') ?? {}), ...mine })
    await set.set('Comfy.ColorPalette', `pegbar-${skin.id}`)
    await set.set('Comfy.VueNodes.Enabled', true)
    await set.set('Comfy.Minimap.Visible', false)
    await set.set('Comfy.Graph.CanvasInfo', false)
    await set.set('Comfy.Graph.LinkMarkers', 0)
    paint(skin)
    drawLinks(skin)
    window.pegbar = { paint, drawLinks, SKINS: all }
  },
})
