import { app } from '/scripts/app.js'
import { pair } from '/underlight/page/knobs/pair.js'
import { follow } from './moment.js'
import { own } from './own.js'
import { door } from './rulers.js'
import { h } from './signs.js'
import { elementOf, isInner, sheets, standing } from './table.js'

const page = document.documentElement, LEAST = 180, APART = 28, SURELY = 48
const print = pair(door), strip = h('div', { className: 'ul-hand ul-before' })
let takeAway = null, at = null

/** The picture before lies whole under the rulers where there is room for it, else as a strip under the new one. The strip keeps its place also
 *  while there is nothing to compare with, so that a new picture moves nothing. */
function place() {
  const all = sheets().filter(({ element }) => element), by = role => all.find(sheet => sheet.role === role), writes = by('writes') ?? by('numbers'), gives = by('gives')
  if (!('ulKnobs' in page.dataset) || isInner(app.canvas.graph) || !writes || !gives) return leave()
  const wide = writes.element.offsetWidth, left = writes.node.pos[0] - gives.node.pos[0], top = writes.node.pos[1] + writes.element.offsetHeight + APART - gives.node.pos[1]
  const from = writes.node.pos[1] + writes.element.offsetHeight, isFree = all.every(({ node }) => node.pos[1] < from || node.pos[0] >= writes.node.pos[0] + wide)
  // The strip makes its sheet higher and would so make room for the whole print, which takes the strip away again. So it does not count, and there has to be room to spare.
  const high = gives.element.offsetHeight - top - (at ? strip.offsetHeight : 0), whole = left <= -wide && high > LEAST + (at ? SURELY : 0) && isFree
  print.classList.toggle('knob-whole', whole)
  if (whole) {
    drop()
    if (print.parentElement !== gives.element) gives.element.append(print)
    Object.assign(print.style, { left: `${left}px`, top: `${top}px`, width: `${wide}px`, height: `${high}px` })
    return
  }
  print.removeAttribute('style')
  if (print.parentElement !== strip) strip.append(print)
  if (at === gives.node) return
  drop()
  takeAway = own(gives.node, 'before', strip)
  at = gives.node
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
