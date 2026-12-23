import { app } from '/scripts/app.js'
import { pair } from '/underlight/page/knobs/pair.js'
import { follow } from './moment.js'
import { own } from './own.js'
import { door } from './rulers.js'
import { h } from './signs.js'
import { elementOf, isInner, sheets, standing } from './table.js'

const page = document.documentElement, TITLE = 30, LEAST = 180, APART = 28, CLOSE = 20, HEAD = 44, SURELY = 48
const print = pair(door), strip = h('div', { className: 'ul-hand ul-before' })
let takeAway = null, at = null

/** The picture before lies whole under the rulers or under the new one where there is room for it, else as a strip under the new one. The strip keeps its place also
 *  while there is nothing to compare with, so that a new picture moves nothing. */
function place() {
  const all = sheets().filter(({ element }) => element), by = role => all.find(sheet => sheet.role === role), writes = by('writes') ?? by('numbers'), gives = by('gives')
  if (!('ulKnobs' in page.dataset) || isInner(app.canvas.graph) || !writes || !gives) return leave()
  const wide = writes.element.offsetWidth, stripHigh = at ? strip.offsetHeight : 0, left = writes.node.pos[0] - gives.node.pos[0], top = writes.node.pos[1] + writes.element.offsetHeight + APART - gives.node.pos[1]
  const from = writes.node.pos[1] + writes.element.offsetHeight, isFree = all.every(({ node }) => node.pos[1] < from || node.pos[0] >= writes.node.pos[0] + wide)
  // The strip makes its sheet higher and would so make room for the whole print, which takes the strip away again. So it does not count, and there has to be room to spare.
  const high = highOf(gives) - top - stripHigh, spare = LEAST + (at ? SURELY : 0), under = left <= -wide && high > spare && isFree && { left, top, width: wide, height: high }
  const lies = under || left <= -wide && below(all, gives, from, highOf(gives) - stripHigh, LEAST + (at ? CLOSE : 0))
  print.classList.toggle('knob-whole', Boolean(lies))
  if (lies) {
    drop()
    if (print.parentElement !== gives.element) gives.element.append(print)
    for (const [side, size] of Object.entries(lies)) print.style[side] = `${size}px`
    return
  }
  print.removeAttribute('style')
  if (print.parentElement !== strip) strip.append(print)
  if (at === gives.node) return
  drop()
  takeAway = own(gives.node, 'before', strip)
  at = gives.node
}
/** ComfyUI adds 232 px for a moment to a sheet that a control of ours came onto. Counted as room, they would call the whole print, which takes the control away again. */
const highOf = ({ node, element }) => Math.min(element.offsetHeight, node.size[1] + TITLE)

/** The place under the new picture down to where the rulers end, and no higher than the picture itself needs. */
function below(all, { node, element }, ends, high, spare) {
  const width = element.offsetWidth, picture = element.querySelector('[data-media-region] img'), its = picture?.naturalWidth ? width * picture.naturalHeight / picture.naturalWidth + HEAD : Infinity
  const top = high + CLOSE, height = Math.min(ends - node.pos[1] - top, its)
  return height > spare && all.every(({ node: other }) => other.pos[1] <= node.pos[1] || other.pos[0] + 1 < node.pos[0]) && { left: 0, top, width, height }
}
function drop() {
  takeAway?.()
  takeAway = at = null
}
function leave() {
  drop()
  print.remove()
}

let due = 0
const soon = () => { cancelAnimationFrame(due); due = requestAnimationFrame(place) }
const grown = new ResizeObserver(soon)
standing((all, why) => {
  grown.disconnect()
  if (why === 'left') return leave()
  for (const { node } of all) if (elementOf(node)) grown.observe(elementOf(node))
  place()
})
new MutationObserver(soon).observe(page, { attributes: true, attributeFilter: ['data-ul-knobs'] })
follow(soon)
