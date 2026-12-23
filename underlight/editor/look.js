import { app } from '/scripts/app.js'
import { canvasColors, skinVars, themeVars, wireColors } from './palette.js'

const root = document.documentElement
const sheetOfStyle = document.head.appendChild(document.createElement('style'))
for (const file of ['paper', 'lamp', 'quiet', 'hand']) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL(`./${file}.css`, import.meta.url) }))

const OURS = { connections_width: 3, render_connections_border: false, linkMarkerShape: 0, links_render_mode: 2, show_info: false }
let worn = null, before = null

/** What stood in a place before we wrote there. A name that was not there is taken out again. */
class Kept {
  constructor(place, written) {
    this.place = place
    this.had = Object.keys(written).map(name => [name, name in place, place[name]])
  }
  putBack() {
    for (const [name, there, value] of this.had) there ? this.place[name] = value : delete this.place[name]
  }
}

/** Everything the skin changes lives in one style sheet and in the canvas of this page. Nothing is written to the person's settings. */
export function wear(skin) {
  worn = skin
  if (!skin) return takeOff()
  const vars = Object.entries({ ...themeVars(skin), ...skinVars(skin) }).map(([name, value]) => `--${name}: ${value} !important;`)
  sheetOfStyle.textContent = `:root[data-underlight] { color-scheme: ${skin.dark ? 'dark' : 'light'} !important; ${vars.join(' ')} }`
  root.dataset.underlight = skin.id
  paintCanvas(skin)
}

function takeOff() {
  if (!root.dataset.underlight) return
  delete root.dataset.underlight
  sheetOfStyle.textContent = ''
  for (const kept of before) kept.putBack()
  before = null
  const { colorPalette, setting } = app.extensionManager
  return colorPalette.loadColorPalette(setting.get('Comfy.ColorPalette') ?? 'dark')
}

function paintCanvas(skin) {
  const canvas = app.canvas
  const wires = wireColors(skin), graph = { ...canvasColors(skin), linkStyle: 'solid' }
  const ours = { ...OURS, clear_background_color: 'transparent', background_image: '', _pattern: undefined, node_title_color: skin.ink, default_link_color: skin.soft }
  before ??= [
    new Kept(window.LiteGraph, graph), new Kept(canvas, ours),
    new Kept(canvas.default_connection_color_byType, wires), new Kept(canvas.constructor.link_type_colors, wires),
  ]
  Object.assign(window.LiteGraph, graph)
  Object.assign(canvas, ours)
  Object.assign(canvas.default_connection_color_byType, wires)
  Object.assign(canvas.constructor.link_type_colors, wires)
  canvas.setDirty(true, true)
}

/** ComfyUI paints its own palette over ours when the person picks one, or when it finishes loading. */
new MutationObserver(() => {
  if (worn && !('paletteSwitching' in root.dataset)) paintCanvas(worn)
}).observe(root, { attributes: true, attributeFilter: ['data-palette-switching'] })
