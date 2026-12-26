import { h } from '../dom.js'
import { say } from '../server.js'
import { icon } from '../icons.js'

const STEP = 1.4, FARTHEST = 4, STILL = 5
let open = null

/**
 * One picture over the whole window, as near as the hand wants it.
 * `shown`: `{ src, small, alt }`, `small` is what stands there until the whole one has come. `step(by)` gives the next one or nothing, `closed()` hears when it goes.
 */
export function closer(shown, { step, closed } = {}) {
  open?.close()
  const from = document.activeElement, host = h('div', { class: 'closer' }), root = host.attachShadow({ mode: 'open' })
  const img = h('img', { draggable: 'false' }), share = h('output', {}), hands = new Map()
  let view = { x: 0, y: 0, scale: 1 }, size = null, start = null, turn = 0
  const button = (sign, words, act, kind = '') => h('button', { type: 'button', class: kind, 'aria-label': say(words), title: say(words), onclick: act }, icon(sign))
  const room = h('div', { class: 'room' }, img)
  const dialog = h('dialog', { tabindex: '-1', 'aria-label': shown.alt, onclose: end }, room, h('div', { class: 'by' }, button('less', 'drawers.smaller', () => by(1 / STEP)), share, button('plus', 'drawers.larger', () => by(STEP))), button('close', 'drawers.close', () => dialog.close(), 'away'))
  root.append(...['/underlight/fonts/roles.css', new URL('./closer.css', import.meta.url).href].map(href => h('link', { rel: 'stylesheet', href })), dialog)
  document.body.append(host)
  open = dialog

  /** The size at which all of it is seen, never larger than it is. */
  const fit = () => size ? Math.min(room.clientWidth / size.wide, room.clientHeight / size.high, 1) : 1
  const most = () => Math.max(FARTHEST, 1 / fit())
  const isFit = () => view.scale < 1.001

  function lay() {
    if (!size) return
    const base = fit(), wide = size.wide * base * view.scale, high = size.high * base * view.scale
    const edge = (at, long, whole) => { const free = Math.max(0, (long - whole) / 2); return Math.min(free, Math.max(-free, at)) }
    view.x = edge(view.x, wide, room.clientWidth)
    view.y = edge(view.y, high, room.clientHeight)
    Object.assign(img.style, { width: `${size.wide * base}px`, height: `${size.high * base}px`, translate: `${view.x}px ${view.y}px`, scale: view.scale })
    share.value = `${Math.round(base * view.scale * 100)}%`
    room.dataset.is = isFit() ? 'fit' : 'near'
  }

  /** `x` and `y` are the place in the window that stays under the hand. */
  function to(scale, x = innerWidth / 2, y = innerHeight / 2) {
    const next = Math.min(most(), Math.max(1, scale)), at = room.getBoundingClientRect(), dx = x - at.left - at.width / 2, dy = y - at.top - at.height / 2, by = next / view.scale
    view = { scale: next, x: dx - (dx - view.x) * by, y: dy - (dy - view.y) * by }
    lay()
  }
  const by = much => to(view.scale * much)

  async function show(one) {
    const mine = ++turn
    shown = one
    dialog.setAttribute('aria-label', one.alt)
    img.alt = one.alt
    view = { x: 0, y: 0, scale: 1 }
    size = one.wide && one.high ? { wide: one.wide, high: one.high } : null
    img.src = one.small
    lay()
    const whole = Object.assign(new Image(), { src: one.src })
    await whole.decode().catch(() => {})
    if (mine !== turn || !whole.naturalWidth) return
    size = { wide: whole.naturalWidth, high: whole.naturalHeight }
    img.src = whole.src
    lay()
  }

  function end() {
    turn++
    removeEventListener('resize', lay)
    host.remove()
    if (open === dialog) open = null
    from?.focus?.({ preventScroll: true })
    closed?.(shown)
  }

  const apart = () => { const [one, other] = [...hands.values()]; return { far: Math.hypot(one.x - other.x, one.y - other.y), x: (one.x + other.x) / 2, y: (one.y + other.y) / 2 } }
  const begins = () => { start = hands.size > 1 ? { ...apart(), scale: view.scale, moved: true } : hands.size ? { ...[...hands.values()][0], view: { ...view }, moved: start?.moved ?? false } : null }
  room.onpointerdown = event => {
    if (event.button) return
    room.setPointerCapture(event.pointerId)
    hands.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (hands.size === 1) start = null
    begins()
  }
  room.onpointermove = event => {
    if (!hands.has(event.pointerId)) return
    hands.set(event.pointerId, { x: event.clientX, y: event.clientY })
    if (hands.size > 1) { const now = apart(); return to(start.scale * now.far / start.far, now.x, now.y) }
    const dx = event.clientX - start.x, dy = event.clientY - start.y
    if (Math.hypot(dx, dy) > STILL) start.moved = true
    if (!start.moved) return
    room.classList.toggle('held', !isFit())
    if (!isFit()) { view = { ...view, x: start.view.x + dx, y: start.view.y + dy }; lay() }
  }
  room.onpointerup = room.onpointercancel = event => {
    if (!hands.delete(event.pointerId)) return
    room.classList.remove('held')
    const was = start
    if (hands.size) return begins()
    start = null
    if (event.type === 'pointercancel') return
    if (was.moved) { const dx = event.clientX - was.x; if (isFit() && event.pointerType === 'touch' && Math.abs(dx) > 48 && was.view) next(dx < 0 ? 1 : -1); return }
    const at = img.getBoundingClientRect(), isOn = event.clientX >= at.left && event.clientX <= at.right && event.clientY >= at.top && event.clientY <= at.bottom
    if (!isOn) return dialog.close()
    // to its own size, or twice as near where that is no nearer
    isFit() ? to(1 / fit() > 1.2 ? 1 / fit() : 2, event.clientX, event.clientY) : to(1)
  }
  room.addEventListener('wheel', event => { event.preventDefault(); to(view.scale * Math.exp(-Math.max(-120, Math.min(120, event.deltaY)) * (event.ctrlKey ? .006 : .0022)), event.clientX, event.clientY) }, { passive: false })

  const next = by => { const one = step?.(by); if (one) show(one) }
  for (const kind of ['keydown', 'keyup', 'keypress', 'paste', 'copy']) host.addEventListener(kind, event => event.stopPropagation())
  dialog.addEventListener('keydown', event => {
    if (event.ctrlKey || event.metaKey || event.altKey) return
    const act = { '+': () => by(STEP), '=': () => by(STEP), '-': () => by(1 / STEP), 0: () => to(1), ArrowLeft: () => next(-1), ArrowRight: () => next(1) }[event.key]
    if (!act) return
    event.preventDefault()
    act()
  })
  addEventListener('resize', lay)
  dialog.showModal()
  dialog.focus()
  show(shown)
}
