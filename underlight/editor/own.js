import { layAgain } from './place.js'
import { elementOf, sheets, standing } from './table.js'

document.head.appendChild(document.createElement('style')).textContent =
  '.lg-node > .ul-head { position: absolute; z-index: 30; right: 24px; top: 1px; height: 28px; display: flex; align-items: center; gap: 18px; pointer-events: auto; } .lg-node > .ul-over { position: absolute; z-index: 1; inset: 28px 0 0; pointer-events: none; } .lg-node[data-collapsed] > :is(.ul-head, .ul-over) { display: none; }'

const watched = new ResizeObserver(layAgain)

/** Put an element of ours on a sheet, below what is there already, or with `head` into its head. With `grow` it takes the height that is left.
 *  With `over` it lies over the whole sheet below the head, takes no room and lets clicks through.
 *  `label` is what ComfyUI calls it to a person.
 *  It takes no part in the job or the file, and stays through a visit inside and in another tab. The same name again exchanges the element.
 *  Returns a function that takes it away.
 *  @param {{ head?: boolean, grow?: boolean, over?: boolean, label?: string }} [how] */
export function own(node, name, element, { head = false, grow = false, over = false, label } = {}) {
  if (head || over) return intoStrip(node, name, element, head ? 'ul-head' : 'ul-over')
  const there = node.widgets?.find(each => each.name === name)
  if (there && there.type !== 'underlight') throw new Error(`${name} is a control of ComfyUI's own on ${node.title}`)
  if (there?.element === element) return () => away(node, there)
  if (there) away(node, there)
  element.dataset.letters = ''
  const high = () => element.offsetHeight
  const widget = node.addDOMWidget(name, 'underlight', element, { serialize: false, hideOnZoom: false, ...(grow ? {} : { getMinHeight: high, getMaxHeight: high }) })
  widget.serialize = false
  if (label) widget.label = label
  if (grow) element.dataset.ulGrows = ''
  else watched.observe(element)
  return () => away(node, widget)
}

/** Nothing of ours stays on these nodes, for a page that draws them the old way. */
export function takeAll(nodes) {
  for (const node of nodes) {
    for (const widget of (node.widgets ?? []).filter(({ type }) => type === 'underlight')) away(node, widget)
    for (const strip of Object.values(strips.get(node) ?? {})) strip.remove()
  }
}

function away(node, widget) {
  watched.unobserve(widget.element)
  if (node.widgets?.includes(widget)) node.removeWidget(widget)
  layAgain()
}

/** A control in the head would make ComfyUI give a sheet with a picture 232 px more, so these places are ours and are hung back when ComfyUI draws the sheet anew. */
const strips = new WeakMap()

function intoStrip(node, name, element, place) {
  if (!strips.has(node)) strips.set(node, {})
  const its = strips.get(node), strip = its[place] ??= stripOf(place)
  const there = [...strip.children].find(each => each.dataset.ulName === name)
  element.dataset.ulName = name
  if (there && there !== element) there.replaceWith(element)
  else if (!there) strip.append(element)
  hang(node)
  return () => element.remove()
}

/** A press on a word of ours is no press on the sheet, or ComfyUI would select it and lay its tools over the head. */
function stripOf(place) {
  const strip = Object.assign(document.createElement('div'), { className: place })
  strip.dataset.letters = ''
  for (const event of ['pointerdown', 'mousedown', 'pointerup', 'click', 'dblclick']) strip.addEventListener(event, told => told.stopPropagation())
  return strip
}

function hang(node, on = elementOf(node)) {
  // After an undo ComfyUI goes on with the element of the node that was there before, and what hung on that one is still in it.
  const mine = Object.values(strips.get(node) ?? {})
  for (const strip of [...on?.children ?? []]) if (strip.matches('.ul-head, .ul-over') && !mine.includes(strip)) strip.remove()
  for (const strip of mine) if (on && strip.parentElement !== on) on.append(strip)
}

const hangAll = () => sheets().forEach(({ node, element }) => hang(node, element))
const drawnAnew = new MutationObserver(hangAll)

standing((all, why) => {
  drawnAnew.disconnect()
  if (why === 'left') return
  hangAll()
  const table = all.find(({ element }) => element)?.element.parentElement
  if (table) drawnAnew.observe(table, { childList: true })
})
