import { button, el } from './ruler.js'
import { sign } from './pencil.js'

let open = null

/** A short list that opens at the thing that was touched, over everything else, so that no sheet moves. `make(close)` gives its rows. */
export function openList(anchor, name, make) {
  const again = open?.anchor === anchor
  open?.close()
  if (again) return
  const place = el('div', 'knob-list')
  Object.assign(place, { popover: 'manual', role: 'group', ariaLabel: name })
  const close = () => {
    if (open?.place !== place) return
    open = null
    place.remove()
    anchor.ariaExpanded = 'false'
    for (const [event, act] of heard) removeEventListener(event, act, true)
  }
  const lay = () => {
    const at = anchor.getBoundingClientRect(), high = place.offsetHeight, wide = place.offsetWidth, below = innerHeight - at.bottom - 12, above = at.top - 12
    const up = high > below && above > below
    place.style.maxHeight = `${Math.max(120, up ? above : below)}px`
    place.style.left = `${Math.max(8, Math.min(at.left - 12, innerWidth - wide - 8))}px`
    place.style.top = up ? `${Math.max(8, at.top - 6 - Math.min(high, above))}px` : `${at.bottom + 6}px`
  }
  const fill = () => { place.replaceChildren(...make({ close, again: () => { fill(); lay() } })); }
  const heard = [
    ['pointerdown', event => { if (!place.contains(event.target) && !anchor.contains(event.target)) close() }],
    ['keydown', event => {
      if (event.key === 'Escape') { event.stopPropagation(); close(); return anchor.focus() }
      const step = { ArrowDown: 1, ArrowUp: -1 }[event.key], rows = [...place.querySelectorAll('button')]
      if (!step || !place.contains(document.activeElement)) return
      event.preventDefault()
      event.stopPropagation()
      rows[(rows.indexOf(document.activeElement) + step + rows.length) % rows.length].focus()
    }],
    ['resize', close]
  ]
  // inside the anchor's own surroundings it has their colours, and the top layer frees it from what they are scaled by
  anchor.parentElement.append(place)
  open = { anchor, place, close }
  anchor.ariaExpanded = 'true'
  for (const event of ['pointerdown', 'wheel', 'keydown', 'click']) place.addEventListener(event, given => given.stopPropagation())
  for (const [event, act] of heard) addEventListener(event, act, true)
  fill()
  place.showPopover()
  lay()
  ;(place.querySelector('[aria-pressed=true]') ?? place.querySelector('button'))?.focus({ preventScroll: true, focusVisible: false })
}

export const listRow = ({ face, name, value, on, lies, act, kind = '' }) => {
  const row = button(`knob-row ${kind}`, act, lies !== undefined && sign(lies ? 'less' : 'plus'), face, el('span', 'knob-what', name), value !== undefined && el('span', 'knob-now', value), on !== undefined && (on ? sign('on') : el('span', 'knob-sign')))
  if ((on ?? lies) !== undefined) row.ariaPressed = String(on ?? lies)
  return row
}
