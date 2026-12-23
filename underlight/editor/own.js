import { elementOf, sheets, standing } from './table.js'

document.head.appendChild(document.createElement('style')).textContent =
  '.lg-node > .ul-head { position: absolute; z-index: 30; right: 12px; top: 1px; height: 28px; display: flex; align-items: center; gap: 14px; pointer-events: auto; } .lg-node[data-collapsed] > .ul-head { display: none; }'

/** Put an element of ours on a sheet, below what is there already, or with `head` into its head. With `grow` it takes the height that is left.
 *  It takes no part in the job or the file, and stays through a visit inside and in another tab. The same name again exchanges the element.
 *  Returns a function that takes it away. */
export function own(node, name, element, { head = false, grow = false } = {}) {
  if (head) return intoHead(node, name, element)
  const there = node.widgets?.find(each => each.name === name)
  if (there && there.type !== 'underlight') throw new Error(`${name} is a control of ComfyUI's own on ${node.title}`)
  if (there?.element === element) return () => away(node, there)
  if (there) away(node, there)
  const high = () => element.offsetHeight
  const widget = node.addDOMWidget(name, 'underlight', element, { serialize: false, hideOnZoom: false, ...(grow ? {} : { getMinHeight: high, getMaxHeight: high }) })
  widget.serialize = false
  return () => away(node, widget)
}

function away(node, widget) {
  if (node.widgets?.includes(widget)) node.removeWidget(widget)
}

/** A control in the head would make ComfyUI give a sheet with a picture 232 px more, so the head is ours and is hung back when ComfyUI draws the sheet anew. */
const heads = new WeakMap()

function intoHead(node, name, element) {
  let strip = heads.get(node)
  if (!strip) heads.set(node, strip = Object.assign(document.createElement('div'), { className: 'ul-head' }))
  const there = [...strip.children].find(each => each.dataset.ulHead === name)
  element.dataset.ulHead = name
  if (there && there !== element) there.replaceWith(element)
  else if (!there) strip.append(element)
  hang(node)
  return () => element.remove()
}

function hang(node, on = elementOf(node)) {
  const strip = heads.get(node)
  if (strip && on && strip.parentElement !== on) on.append(strip)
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
