import { app } from '/scripts/app.js'
import { faceOf } from '/underlight/fonts/type.js'
import { canvasColors, skinVars, themeVars, wireColors } from './palette.js'

const root = document.documentElement
const sheetOfStyle = document.head.appendChild(document.createElement('style'))
const styles = [...['faces', 'roles'].map(file => `/underlight/fonts/${file}.css`), ...['paper', 'lamp', 'quiet', 'hand', 'inside'].map(file => new URL(`./${file}.css`, import.meta.url))]
for (const href of styles) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href }))

/** The grain of the paper is drawn once: a filter in a style sheet would be worked out anew at every zoom. */
const GRAIN = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="640"><filter id="f" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".05 .07" numOctaves="4" seed="7" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 .45  0 0 0 0 .6  0 0 0 0 .58  .9 0 0 0 -.3"/></filter><filter id="g" x="0" y="0" width="100%" height="100%"><feTurbulence type="fractalNoise" baseFrequency=".6 .35" numOctaves="2" seed="3" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 .3  0 0 0 0 .42  0 0 0 0 .42  .9 0 0 0 -.38"/></filter><g opacity=".5"><rect width="640" height="640" filter="url(#f)" opacity=".42"/><rect width="640" height="640" filter="url(#g)" opacity=".6"/></g></svg>`
let grain
async function drawGrain() {
  const image = new Image(640, 640)
  image.src = `data:image/svg+xml,${encodeURIComponent(GRAIN)}`
  await image.decode()
  const canvas = new OffscreenCanvas(640, 640)
  canvas.getContext('2d').drawImage(image, 0, 0)
  document.head.appendChild(document.createElement('style')).textContent = `:root[data-underlight] { --ul-grain: url(${URL.createObjectURL(await canvas.convertToBlob())}) }`
}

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
  grain ??= drawGrain().catch(error => console.warn('Underlight', error))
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
  const wires = wireColors(skin), face = faceOf('file') || window.LiteGraph.NODE_FONT, graph = { ...canvasColors(skin), linkStyle: 'solid', NODE_FONT: face, GROUP_FONT: face }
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

/** A canvas asks for a typeface only when it draws with it, and is not drawn again when it has come. */
document.fonts.addEventListener('loadingdone', () => worn && app.canvas?.setDirty(true, true))
for (const link of document.querySelectorAll('link[href*="/underlight/fonts/"]')) link.addEventListener('load', () => worn && paintCanvas(worn))

/** ComfyUI paints its own palette over ours when the person picks one, or when it finishes loading. */
new MutationObserver(() => {
  if (worn && !('paletteSwitching' in root.dataset)) paintCanvas(worn)
}).observe(root, { attributes: true, attributeFilter: ['data-palette-switching'] })
