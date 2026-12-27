import { follow, moment } from './moment.js'
import { atOnce } from './rulers.js'
import { sheetAt, sheets, standing } from './table.js'

const page = document.documentElement
const HEAD = 24, STRENGTH = { rest: 1, broken: 1, drawing: .85, done: .5 }, REACH = 640, SOON = 200, BETWEEN = 120, STEP = 8
const lamp = Object.assign(document.createElement('div'), { className: 'ul-lamp' })
let last = '', lit = null

/** Where the work is, else the finished picture, else where one writes. Open rulers keep the light: beside a chat, and where a picture takes a moment only, it would jump to and fro with every turn of them. */
function wanted(all) {
  const { phase, at, preview } = moment(), by = role => all.find(sheet => sheet.role === role)
  if (page.hasAttribute('data-ul-knobs') && (phase !== 'drawing' || page.hasAttribute('data-ul-pane') || atOnce()) && !page.hasAttribute('data-ul-inside') && (by('writes') ?? by('numbers'))) return by('writes') ?? by('numbers')
  if (phase !== 'drawing') last = ''
  else if (at) last = at
  return (phase === 'drawing' && ((preview && !page.hasAttribute('data-ul-inside') && by('gives')) || sheetAt(last))) || by(phase === 'done' ? 'gives' : 'writes') || by('numbers') || all[0]
}

function light() {
  const all = standingNow(), sheet = wanted(all), before = lit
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
  around = 0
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

/** The lamp lies under its sheet at once. The sheets around are painted anew for every change of theirs, so while something is dragged they follow a few times a second. */
function lay(all) {
  const under = all.find(({ node }) => node === lit)
  if (!under) return
  const strength = STRENGTH[moment().phase], { x, y, w, h } = boxOf(under)
  Object.assign(lamp.style, { translate: `${x}px ${y}px`, width: `${w}px`, height: `${h}px` })
  lamp.style.setProperty('--ul-strength', strength)
  const wait = around + BETWEEN - performance.now()
  clearTimeout(late)
  if (wait > 0) late = setTimeout(() => lay(standingNow()), wait)
  else shine(all, under, strength)
}

let around = 0, late = 0
function shine(all, under, strength) {
  around = performance.now()
  const b = boxOf(under), cx = b.x + b.w / 2, cy = b.y + b.h / 2
  for (const sheet of all) {
    const r = boxOf(sheet), gx = Math.max(b.x - r.x - r.w, r.x - b.x - b.w, 0), gy = Math.max(b.y - r.y - r.h, r.y - b.y - b.h, 0), wide = gx >= gy
    const dx = r.x + r.w / 2 - cx, dy = r.y + r.h / 2 - cy, long = Math.hypot(dx, dy) || 1, px = value => `${Math.round(value / STEP) * STEP}px`
    const set = [(dx / long).toFixed(1), (dy / long).toFixed(1), px(between(cx, r.x, r.x + r.w) - r.x), px(between(cy, r.y, r.y + r.h) - r.y), wide ? '340px' : '620px', wide ? '620px' : '340px',
      px(wide ? r.w * 1.3 : r.w * 2), px(wide ? r.h * 2 : r.h * 1.3), sheet === under ? '0' : (strength * between(1 - Math.hypot(gx, gy) / REACH, 0, 1)).toFixed(2)]
    const had = boxes.get(sheet.element) ?? []
    set.forEach((value, at) => { if (value !== had[at]) sheet.element.style.setProperty(SIDES[at], value) })
    boxes.set(sheet.element, set)
  }
}

/** A sheet that is dragged, pulled larger or fills with a picture takes the light with it. */
let due = 0
const standingNow = () => sheets().filter(({ element }) => element)
const again = () => { due ||= requestAnimationFrame(() => { due = 0; lay(standingNow()) }) }
const moved = new MutationObserver(again), grown = new ResizeObserver(again)

standing((all, why) => {
  moved.disconnect()
  grown.disconnect()
  light()
  for (const { element } of all) if (element) moved.observe(element, { attributes: true, attributeFilter: ['style'] }), grown.observe(element)
})
follow(light)
new MutationObserver(light).observe(page, { attributes: true, attributeFilter: ['data-ul-knobs'] })
