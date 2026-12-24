import { h, remember, remembered } from '../dom.js'
import { say } from '../server.js'
import { show, view } from '../state.js'
import { atFeed } from '../at_feed.js'
import { laidIn, settled, sizeName } from './where.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('placing.css', import.meta.url).href }))

const KEPT = 'underlight-slip', BEGINS = 5, form = document.getElementById('work'), body = document.body
const phone = matchMedia('(max-width: 700px)')
let places = {}
try { places = JSON.parse(remembered(KEPT)) ?? {} } catch { /* the slip lies where it begins */ }

const root = document.documentElement
const size = () => sizeName(root.clientWidth, root.clientHeight)
const shell = () => { const bar = document.getElementById('bar').getBoundingClientRect(), bags = document.getElementById('bags').getBoundingClientRect(); return { wide: root.clientWidth, high: root.clientHeight, top: bar.bottom, bottom: Math.min(bags.top || Infinity, root.clientHeight) } }
/** On a phone the thumb is at the bottom, and so is the slip. */
export const place = () => places[size()] ?? { at: phone.matches ? 'bottom' : 'top' }
export function putSlip(now) {
  places = { ...places, [size()]: now }
  remember(KEPT, JSON.stringify(places))
  show()
}

function lay() {
  const on = atFeed() && !body.classList.contains('blank-room'), now = on ? place() : { at: 'top' }
  body.classList.toggle('slip-low', now.at === 'bottom')
  body.classList.toggle('slip-free', now.at === 'free')
  if (now.at === 'free') {
    const { left, above, below } = laidIn(now, form.offsetWidth, shell())
    Object.assign(form.style, { left: `${left}px`, top: above === undefined ? 'auto' : `${above}px`, bottom: below === undefined ? 'auto' : `${below}px` })
  } else Object.assign(form.style, { left: '', top: '', bottom: '' })
}
view(lay)
addEventListener('resize', () => { if (atFeed()) show() })

/** Everything on the slip that is not for writing or pressing is there to take it by. */
const FIXED = 'button, a, textarea, input, label, .menu-glass, .key, .ul-read, [popover]'
form.addEventListener('pointerdown', event => {
  if (event.button || phone.matches || !atFeed() || body.classList.contains('blank-room') || !event.target.closest('.dock') || event.target.closest(FIXED)) return
  const dock = form.querySelector('.dock'), begins = dock.getBoundingClientRect(), { clientX, clientY, pointerId } = event
  let to = null
  const move = ({ clientX: x, clientY: y }) => {
    if (!to && Math.hypot(x - clientX, y - clientY) < BEGINS) return
    if (!to) { form.setPointerCapture(pointerId); body.classList.add('slip-moves') }
    const box = { left: begins.left + x - clientX, top: begins.top + y - clientY, wide: begins.width, high: begins.height }, window = shell()
    to = settled(box, window)
    // near a place that holds it, it lies there already while it is still in the hand
    const left = to.at === 'free' ? to.x - box.wide / 2 : (window.wide - box.wide) / 2, top = to.at === 'top' ? window.top + 4 : to.at === 'bottom' ? window.bottom - box.high - 10 : to.above ?? window.high - to.below - box.high
    body.classList.toggle('slip-holds', to.at !== 'free')
    form.style.translate = `${left - begins.left}px ${top - begins.top}px`
  }
  const end = kept => {
    for (const [name, act] of heard) removeEventListener(name, act, true)
    if (!to) return
    form.style.translate = ''
    body.classList.remove('slip-moves', 'slip-holds')
    kept ? putSlip(to) : show()
  }
  const heard = [['pointermove', move], ['pointerup', () => end(true)], ['pointercancel', () => end(false)], ['keydown', key => { if (key.key === 'Escape' && to) { key.preventDefault(); key.stopImmediatePropagation(); end(false) } }]]
  for (const [name, act] of heard) addEventListener(name, act, true)
})

/** For whoever does not drag: the same two places, by name. */
export const placeChoice = opt => !phone.matches && h('div', { class: 'several', role: 'radiogroup', 'aria-label': say('placing.name') }, ...['top', 'bottom'].map(at => opt('slip', at, say(`placing.${at}`), place().at === at, () => putSlip({ at }))))
