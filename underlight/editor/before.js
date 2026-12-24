import { app } from '/scripts/app.js'
import { pair } from '/underlight/page/knobs/pair.js'
import { follow } from './moment.js'
import { own } from './own.js'
import { say } from './hub.js'
import { door, topOf } from './rulers.js'
import { h } from './signs.js'
import { elementOf, isInner, sheets, standing } from './table.js'

const page = document.documentElement, TITLE = 30, LEAST = 180, APART = 28, CLOSE = 20, HEAD = 44, SURELY = 48
const print = pair(door), made = h('button', { type: 'button', className: 'ul-made', onclick: takeSeed }), strip = h('div', { className: 'ul-hand ul-before' }, made)
let takeAway = null, at = null, shape = 0

/** The picture before lies whole under the rulers or under the new one where there is room for it, else as a strip under the new one. The strip keeps its place also
 *  while there is nothing to compare with, so that a new picture moves nothing. Beside a chat it also stays above a whole picture: there its height decides
 *  how the sheets lie, and with it coming and going they would take turns for ever. */
function place() {
  const all = sheets().filter(({ element }) => element), by = role => all.find(sheet => sheet.role === role), writes = by('writes') ?? by('numbers'), gives = by('gives')
  if (!('ulKnobs' in page.dataset) || isInner(app.canvas.graph) || !writes || !gives) return leave()
  const stays = 'ulPane' in page.dataset, wide = writes.element.offsetWidth, stripHigh = at && !stays ? strip.offsetHeight : 0, left = writes.node.pos[0] - gives.node.pos[0], top = writes.node.pos[1] + writes.element.offsetHeight + APART - gives.node.pos[1]
  const from = writes.node.pos[1] + writes.element.offsetHeight, isFree = all.every(({ node }) => node.pos[1] < from || node.pos[0] >= writes.node.pos[0] + wide)
  // The strip makes its sheet higher and would so make room for the whole print, which takes the strip away again. So it does not count, and there has to be room to spare.
  const high = highOf(gives) - top - stripHigh, spare = LEAST + (at ? SURELY : 0), under = left <= -wide && high > spare && isFree && { left, top, width: wide, height: high }
  const lies = under || left <= -wide && below(all, gives, from, highOf(gives) - stripHigh, LEAST + (at ? CLOSE : 0))
  print.classList.toggle('knob-whole', Boolean(lies))
  if (lies) {
    stays ? hold(gives.node) : drop()
    if (print.parentElement !== gives.element) gives.element.append(print)
    for (const [side, size] of Object.entries(lies)) print.style[side] = `${size}px`
    return caption()
  }
  print.removeAttribute('style')
  if (print.parentElement !== strip) strip.append(print)
  hold(gives.node)
  caption()
}
function hold(node) {
  if (at === node) return
  drop()
  takeAway = own(node, 'before', strip)
  at = node
}
/** The seed of the picture that lies there, as long as nothing else is in its strip. Where the sheet has another one by now, a press puts this one back. */
function caption() {
  const { state, settings } = topOf() ?? {}, isFree = !door.before() || print.parentElement !== strip
  const text = isFree && state === 'done' && settings?.seed !== undefined ? say('editor.seed_here', { value: settings.seed }) : ''
  if (made.textContent !== text) made.textContent = text
  made.disabled = !text || door.values().seed?.value === settings.seed
}
function takeSeed() {
  door.turn({ seed: topOf().settings.seed }, { still: false })
  door.letGo()
}
/** ComfyUI adds 232 px for a moment to a sheet that a control of ours came onto. Counted as room, they would call the whole print, which takes the control away again. */
const highOf = ({ node, element }) => Math.min(element.offsetHeight, node.size[1] + TITLE)

/** The place under the new picture down to where the rulers end, and no higher than the picture itself needs. */
function below(all, { node, element }, ends, high, spare) {
  const width = element.offsetWidth, picture = element.querySelector('[data-media-region] img')
  // A new picture says its shape only when it is there. Until then it is the shape of the one before.
  if (picture?.naturalWidth) shape = picture.naturalHeight / picture.naturalWidth
  const its = shape ? width * shape + HEAD : Infinity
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
door.heed(caption)
new MutationObserver(soon).observe(page, { attributes: true, attributeFilter: ['data-ul-knobs'] })
follow(soon)
document.addEventListener('load', ({ target }) => target.closest?.('.lg-node [data-media-region]') && soon(), true)
