import { h, remember, remembered } from '../dom.js'
import { say } from '../server.js'
import { icon } from '../icons.js'
import { face } from './tiles.js'

const KEPT = 'underlight.gallery', LEAST = .4, MOST = 4.5, STEP = 1.25, RESTS = 180
const WIDTHS = [480, 960, 1920]
const within = value => Math.min(MOST, Math.max(LEAST, value))
const number = value => Number(value) || 1

/** How large the pictures of the gallery lie: by a slider, with Ctrl and the wheel, with two fingers, with + and −. The picture under the hand stays where it is. */
export function zoom(place) {
  let near = within(number(remembered(KEPT))), rests = 0
  const fingers = new Map()
  let began = null, pinched = false, zoomed = 0

  const slider = h('input', { type: 'range', min: String(Math.log(LEAST)), max: String(Math.log(MOST)), step: '0.01', oninput: () => turn(Math.exp(Number(slider.value))) })
  const element = h('div', { class: 'near' }, icon('quarters'), slider, icon('image'))

  /** Reduced pictures come as large as they lie, never smaller than they came before. */
  function sharpen() {
    for (const tile of place.querySelectorAll('.sittings .tile')) {
      const img = tile.firstElementChild, wide = img.clientWidth * devicePixelRatio, now = Number(img.dataset.width), wanted = WIDTHS.find(width => width >= wide * .8) ?? WIDTHS.at(-1)
      if (!wide || wanted <= now) continue
      img.dataset.width = wanted
      img.src = face({ id: tile.dataset.id, face: img.dataset.face }, wanted)
    }
  }

  function lay() {
    place.style.setProperty('--near', near)
    slider.value = String(Math.log(near))
    clearTimeout(rests)
    rests = setTimeout(sharpen, RESTS)
  }

  function turn(value, x = innerWidth / 2, y = place.getBoundingClientRect().top + 40) {
    const all = [...place.querySelectorAll('.sittings .tile')], far = tile => { const at = tile.getBoundingClientRect(); return Math.hypot(Math.max(at.left - x, 0, x - at.right), Math.max(at.top - y, 0, y - at.bottom)) }
    const held = all.length && all.reduce((one, other) => far(other) < far(one) ? other : one), was = held && held.getBoundingClientRect(), share = was && (y - was.top) / was.height
    near = within(value)
    lay()
    remember(KEPT, near.toFixed(3))
    if (held) { const at = held.getBoundingClientRect(); place.scrollTop += at.top + share * at.height - y }
  }

  const apart = () => { const [one, other] = [...fingers.values()]; return { far: Math.hypot(one.x - other.x, one.y - other.y), x: (one.x + other.x) / 2, y: (one.y + other.y) / 2 } }
  const isOn = () => element.isConnected && place.querySelector('.sittings')
  place.addEventListener('wheel', event => {
    if (!event.ctrlKey || !isOn()) return
    event.preventDefault()
    turn(near * Math.exp(-Math.max(-120, Math.min(120, event.deltaY)) * .0025), event.clientX, event.clientY)
  }, { passive: false })
  place.addEventListener('pointerdown', event => {
    if (event.pointerType !== 'touch' || !isOn()) return
    // the first finger of a new touch: one that left with its picture was never heard to rise
    if (event.isPrimary) { fingers.clear(); pinched = false }
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (fingers.size === 2) { began = { ...apart(), near }; pinched = true }
  })
  // two fingers belong to the size, one goes on rolling
  place.addEventListener('touchmove', event => { if (event.touches.length > 1 && isOn()) event.preventDefault() }, { passive: false })
  place.addEventListener('pointermove', event => {
    if (!fingers.has(event.pointerId)) return
    fingers.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (fingers.size !== 2 || !began) return
    const now = apart()
    turn(began.near * now.far / began.far, now.x, now.y)
  })
  // a finger that zoomed has not pressed the picture under it
  for (const kind of ['pointerup', 'pointercancel']) place.addEventListener(kind, event => {
    if (pinched) zoomed = event.timeStamp
    fingers.delete(event.pointerId)
    began = null
  }, true)
  place.addEventListener('click', event => { if (event.timeStamp - zoomed < 400 && zoomed) { event.preventDefault(); event.stopPropagation() } }, true)
  place.addEventListener('keydown', event => {
    const by = { '+': STEP, '=': STEP, '-': 1 / STEP }[event.key]
    if (!by || event.ctrlKey || event.metaKey || event.altKey || !isOn() || event.target.closest('input, select')) return
    event.preventDefault()
    turn(near * by)
  })
  return { element, lay() { slider.setAttribute('aria-label', say('drawers.size')); lay() } }
}
