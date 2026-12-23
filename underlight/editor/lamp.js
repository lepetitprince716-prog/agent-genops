import { follow, moment } from './moment.js'
import { sheetAt, sheets, standing } from './table.js'

const page = document.documentElement
const HEAD = 24, STRENGTH = { rest: 1, broken: 1, drawing: .85, done: .5 }, REACH = 640, SOON = 200
const lamp = Object.assign(document.createElement('div'), { className: 'ul-lamp' })
let last = '', lit = null

/** Where the work is, else the finished picture, else where one writes. */
function wanted(all) {
  const { phase, at, preview } = moment(), by = role => all.find(sheet => sheet.role === role)
  if (phase !== 'drawing') last = ''
  else if (at) last = at
  return (phase === 'drawing' && ((preview && by('gives')) || sheetAt(last))) || by(phase === 'done' ? 'gives' : 'writes') || all[0]
}

function light() {
  const all = sheets().filter(({ element }) => element), sheet = wanted(all), before = lit
  lit = sheet?.node ?? null
  for (const { node, element } of all) {
    element.toggleAttribute('data-ul-lit', node === lit)
    element.toggleAttribute('data-ul-stack', Boolean(node.subgraph))
  }
  clean(all)
  page.toggleAttribute('data-ul-lamp', Boolean(sheet))
  if (!sheet) return lamp.remove()
  const table = sheet.element.parentElement
  if (lamp.parentElement !== table) table.prepend(lamp)
  lay(all)
  if (before && before !== lit) travel()
}

/** From one sheet to another. The long way over the table is still to come. */
function travel() {
  if (!matchMedia('(prefers-reduced-motion: reduce)').matches) lamp.animate([{ opacity: 0 }, { opacity: 1 }], SOON)
}

const boxes = new Map(), SIDES = ['dx', 'dy', 'nx', 'ny', 'fw', 'fh', 'dw', 'dh', 'by'].map(name => `--ul-${name}`)

/** ComfyUI takes the element of one file for the node of the same number in the next, so nothing of ours may stay on it. */
function clean(all) {
  for (const element of boxes.keys()) {
    if (all.some(sheet => sheet.element === element)) continue
    boxes.delete(element)
    for (const name of SIDES) element.style.removeProperty(name)
    element.removeAttribute('data-ul-lit')
    element.removeAttribute('data-ul-stack')
  }
}

const boxOf = ({ node, element }) => ({ x: node.pos[0], y: node.pos[1] - 30 - HEAD, w: element.offsetWidth, h: element.offsetHeight + HEAD })
const between = (value, low, high) => Math.min(high, Math.max(low, value))

/** The lamp under its sheet, and on every other sheet the side the light comes from. */
function lay(all) {
  const under = all.find(({ node }) => node === lit)
  if (!under) return
  const strength = STRENGTH[moment().phase], b = boxOf(under), cx = b.x + b.w / 2, cy = b.y + b.h / 2
  Object.assign(lamp.style, { translate: `${b.x}px ${b.y}px`, width: `${b.w}px`, height: `${b.h}px` })
  lamp.style.setProperty('--ul-strength', strength)
  for (const sheet of all) {
    const r = boxOf(sheet), key = [r.x, r.y, r.w, r.h, b.x, b.y, b.w, b.h, strength].join()
    if (boxes.get(sheet.element) === key) continue
    boxes.set(sheet.element, key)
    const gx = Math.max(b.x - r.x - r.w, r.x - b.x - b.w, 0), gy = Math.max(b.y - r.y - r.h, r.y - b.y - b.h, 0), wide = gx >= gy
    const dx = r.x + r.w / 2 - cx, dy = r.y + r.h / 2 - cy, long = Math.hypot(dx, dy) || 1
    const set = { dx: (dx / long).toFixed(3), dy: (dy / long).toFixed(3), nx: `${between(cx, r.x, r.x + r.w) - r.x}px`, ny: `${between(cy, r.y, r.y + r.h) - r.y}px`,
      fw: wide ? '340px' : '620px', fh: wide ? '620px' : '340px', dw: `${wide ? r.w * 1.3 : r.w * 2}px`, dh: `${wide ? r.h * 2 : r.h * 1.3}px`,
      by: sheet === under ? 0 : (strength * between(1 - Math.hypot(gx, gy) / REACH, 0, 1)).toFixed(3) }
    for (const [name, value] of Object.entries(set)) sheet.element.style.setProperty(`--ul-${name}`, value)
  }
}

/** A sheet that is dragged, pulled larger or fills with a picture takes the light with it. */
let due = 0
const again = () => { due ||= requestAnimationFrame(() => { due = 0; lay(sheets().filter(({ element }) => element)) }) }
const moved = new MutationObserver(again), grown = new ResizeObserver(again)

standing((all, why) => {
  moved.disconnect()
  grown.disconnect()
  light()
  for (const { element } of all) if (element) moved.observe(element, { attributes: true, attributeFilter: ['style'] }), grown.observe(element)
})
follow(light)
