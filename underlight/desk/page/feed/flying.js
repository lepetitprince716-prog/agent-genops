import { h } from '../dom.js'

const LASTS = 260
const still = matchMedia('(prefers-reduced-motion: reduce)')
let from = null

/** The words leave the slip: where they lay when the press went out. */
export function leaves(words) {
  const text = document.querySelector('.dock .slip'), box = text?.getBoundingClientRect()
  from = words && box?.width && !still.matches ? { words, box } : null
}

/** They come to lie beside the new press as its yellow note, on a way nobody has to wait for. */
export function arrives(press) {
  const note = press.querySelector('.sentence'), its = from
  from = null
  if (!its || !note || note.textContent.replaceAll('\u200b', '') !== its.words) return
  const to = note.getBoundingClientRect(), style = getComputedStyle(note)
  if (!to.width || to.top > innerHeight) return
  const flies = h('div', { class: 'flies', 'aria-hidden': 'true', style: `left:${to.left}px;top:${to.top}px;width:${to.width}px;height:${to.height}px;padding:${style.padding}` }, its.words)
  document.body.append(flies)
  note.style.visibility = 'hidden'
  const done = () => { flies.remove(); note.style.visibility = '' }
  flies.animate([{ transform: `translate(${its.box.left - to.left}px, ${its.box.top - to.top}px)` }, { transform: 'none' }], { duration: LASTS, easing: 'cubic-bezier(.3, 0, .2, 1)' }).finished.then(done, done)
}
