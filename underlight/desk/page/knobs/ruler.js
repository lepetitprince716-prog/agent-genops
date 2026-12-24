import { drawn, ruled, sign } from './pencil.js'
import { kept, nudged, plain, same, share, snapped, standing, ticks, valueAt, within, worded } from './places.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('knobs.css', import.meta.url).href }))

export const el = (tag, name, ...inside) => {
  const element = document.createElement(tag)
  if (name) element.className = name
  element.append(...inside.filter(part => part || part === 0))
  return element
}
export const button = (name, act, ...inside) => {
  const element = el('button', name, ...inside)
  element.type = 'button'
  element.addEventListener('click', act)
  return element
}

const RESTS = 300, REACH = 12
/** Where the line lies, how far the marks and the grip reach above it, and how strong it is drawn. */
const TALL = { base: 30, tall: 17, small: 9, grip: [1, 38], line: 5.2 }, SLIM = { base: 14, tall: 8, small: 4, grip: [1, 19], line: 3.6 }
const KEYS = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5, Home: -1e9, End: 1e9 }

/** The scale alone: a pencil line with its marks, the grip, the dot, and the hand on them. `places` says where a value lies; without it the range fills the whole width.
 *  `moved(value)` comes at every move, `rested()` once when the hand is off, `back()` instead of the dot for a double click. `zero` is where the strong line begins. */
export function scale({ knob, places, moved, rested, back, slim = false, zero = knob.low < 0 && knob.high > 0 ? 0 : knob.low }) {
  const made = slim ? SLIM : TALL, BASE = made.base
  const marks = el('div', 'knob-marks'), was = el('div', 'knob-was'), done = el('div', 'knob-done'), grip = el('div', 'knob-grip'), dot = el('div', 'knob-dot')
  const element = el('div', 'knob-scale', marks, was, done, grip, dot)
  Object.assign(element, { tabIndex: 0, role: 'slider', ariaLabel: knob.title ? `${knob.name} ${knob.title}` : knob.name, ariaValueMin: String(knob.low), ariaValueMax: String(knob.high) })
  // ComfyUI zooms its table with every wheel, except over what is marked so and has the focus
  element.dataset.captureWheel = 'true'
  let its = { value: knob.low }, wide = 0, held = false, waits = 0
  const x = value => places ? places.x(value) - places.from : share(knob, value) * wide
  const at = given => places ? places.value(given + places.from) : valueAt(knob, given / wide)
  const isInside = value => typeof value === 'number' && value >= knob.low - 1e-6 && value <= knob.high + 1e-6

  function draw() {
    wide = element.offsetWidth
    if (!wide) return
    const seed = 5 + Math.round(wide) + knob.name.length
    marks.replaceChildren(drawn(ticks(knob, wide).map(({ value, tall }) => `<path d="M${within(x(value), 1, wide - 1).toFixed(1)} ${BASE - (tall ? made.tall : made.small)}V${BASE}" stroke="var(--knob-${tall ? 'mark' : 'tick'})" stroke-width="${tall ? 2 : 1.5}"/>`).join('')
      + `<path d="${ruled(1, wide - 1, BASE, { width: 2, seed })}" fill="var(--knob-tick)"/>`))
    done.replaceChildren(drawn(`<path d="${ruled(1, wide - 1, BASE, { width: made.line, seed })}" fill="var(--knob-mark)"/>`))
    grip.replaceChildren(drawn(`<path d="${ruled(...made.grip, 0, { width: made.line + .2, shake: .3, seed: 9, upright: true })}" transform="rotate(-.8 0 ${BASE})" fill="var(--knob-mark)"/>`))
    dot.replaceChildren(drawn(`<circle r="${slim ? 3.6 : 5}" fill="var(--knob-paper)" stroke="var(--knob-mark)" stroke-width="2.4"/>`))
    lie()
  }
  function lie(loose) {
    const mark = within(loose ?? x(its.value), 0, wide)
    grip.style.transform = `translateX(${mark.toFixed(2)}px)`
    const begins = zero > knob.low ? x(zero) : -4
    done.style.clipPath = `inset(-10px ${(wide - Math.max(mark, begins)).toFixed(2)}px -10px ${Math.min(mark, begins).toFixed(2)}px)`
    was.hidden = !isInside(its.was) || same(its.was, its.value)
    if (!was.hidden) was.style.transform = `translateX(${x(its.was).toFixed(2)}px)`
    dot.hidden = !isInside(knob.tested)
    if (!dot.hidden) dot.style.transform = `translate(${within(x(knob.tested), 2, wide - 2).toFixed(2)}px, ${BASE}px)`
    element.ariaValueNow = String(its.value)
    element.ariaValueText = worded(knob, its.value)
  }
  const settle = () => { element.classList.add('knob-settles'); setTimeout(() => element.classList.remove('knob-settles'), 140) }
  const set = value => { if (!same(value, its.value)) { its.value = value; moved(value) } }
  const end = () => { clearTimeout(waits); waits = 0; rested() }

  function follow(event, moves) {
    pulled ||= moves
    // the table of ComfyUI is scaled
    const box = element.getBoundingClientRect(), loose = within((event.clientX - box.left) / box.width * wide, 0, wide)
    set(snapped(knob, at(loose)))
    lie(loose)
  }
  let from, pulled = false
  element.addEventListener('pointerdown', event => {
    if (event.button) return
    event.stopPropagation()
    held = true
    pulled = false
    from = its.value
    clearTimeout(waits)
    element.setPointerCapture(event.pointerId)
    element.focus({ preventScroll: true, focusVisible: false })
    follow(event)
  })
  element.addEventListener('pointermove', event => { if (held) event.stopPropagation(), follow(event, true) })
  const drop = () => {
    if (!held) return
    held = false
    settle()
    lie()
    // a press may be the first of a double click, which means the dot
    if (pulled && !same(from, its.value)) end()
    else if (waits || !same(from, its.value)) waits = setTimeout(end, RESTS)
  }
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture']) element.addEventListener(event, drop)
  element.addEventListener('dblclick', event => { event.stopPropagation(); if (back) back(); else if (isInside(knob.tested)) { settle(); set(knob.tested); lie(); end() } })
  const nudge = steps => {
    settle()
    set(nudged(knob, its.value, steps))
    lie()
    clearTimeout(waits)
    waits = setTimeout(end, RESTS)
  }
  element.addEventListener('wheel', event => {
    if (!element.matches(':focus') || event.ctrlKey) return
    event.preventDefault()
    event.stopPropagation()
    nudge(event.deltaY < 0 ? 1 : -1)
  }, { passive: false })
  element.addEventListener('keydown', event => {
    if (!(event.key in KEYS) || event.ctrlKey || event.metaKey || event.altKey) return
    event.preventDefault()
    event.stopPropagation()
    nudge(KEYS[event.key])
  })
  element.addEventListener('blur', () => { if (waits) end() })
  new ResizeObserver(() => { if (element.offsetWidth !== wide) draw() }).observe(element)

  return {
    element, nudge, draw,
    busy: () => held || waits > 0,
    was(value) { its.was = value; if (wide && !held) lie() },
    /** News for a value under the hand waits. */
    show(value, before) {
      if (held || waits) return false
      if (!same(value, its.value)) settle()
      its = { value, was: before }
      if (wide) lie()
      return true
    }
  }
}

/** A number that can be written over. A typed one is kept as it was typed; only the range holds it. `grows` is off where the row gives all of them one width. */
export function field({ knob, typed, nudge, beyond, grows = true, name = 'knob-value', says = value => worded(knob, value) }) {
  const input = Object.assign(el('input'), { inputMode: 'decimal', autocomplete: 'off', spellcheck: false, ariaLabel: knob.title ? `${knob.name} ${knob.title}` : knob.name })
  const element = el('label', name, input)
  let shown = ''
  const isIn = () => input.matches(':focus')
  const write = value => { shown = says(value); if (!isIn()) input.value = shown, fits() }
  input.addEventListener('focus', () => input.select())
  input.addEventListener('input', () => fits())
  input.addEventListener('pointerup', event => { if (input.selectionStart === input.selectionEnd && isIn() && !input.dataset.in) event.preventDefault(), input.select(); input.dataset.in = 1 })
  input.addEventListener('keydown', event => {
    event.stopPropagation()
    if (event.key === 'Enter') event.preventDefault(), take(), input.blur()
    if (event.key === 'Escape') input.value = shown, input.blur()
    if (nudge && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) event.preventDefault(), nudge(event.key === 'ArrowUp' ? 1 : -1), input.value = shown, input.select()
  })
  function take() {
    const wanted = Number(input.value.trim().replace(',', '.').replace(/[^\d.eE+-]/g, ''))
    if (input.value === shown || !input.value.trim() || !Number.isFinite(wanted)) return void (input.value = shown)
    const value = knob.whole || Number.isInteger(knob.step) ? Math.round(kept(knob, wanted)) : kept(knob, wanted)
    write(value)
    input.value = shown
    fits()
    typed(value)
    if (wanted < knob.low - 1e-6 || wanted > knob.high + 1e-6) beyond?.(value)
  }
  // the key or the press that ends the typing goes on to the next place first
  input.addEventListener('blur', () => { delete input.dataset.in; setTimeout(take) })
  /** The place is as wide as the range needs, and wider for a number that was typed finer. A dot is half a digit. */
  const wide = said => said.length - (said.includes('.') ? .55 : 0), widest = Math.max(...[knob.low, knob.high, ...knob.grows ? [knob.low * 1.5] : []].map(value => wide(says(value))))
  function fits() { if (grows) input.style.width = `${Math.max(widest, wide(input.value)).toFixed(2)}ch` }
  fits()
  return { element, input, write, isIn }
}

/**
 * One value that can be turned. `knob` as `knobs_of` tells it, `say(key, facts)` the words.
 * `turned(value, { still })` at every move and once more with `still: false`, then `letGo()`: one step back undoes a whole turn.
 * `five()`, if it can be tried at five places. `back()` lays the picture of `before` on top; without it touching that number turns to it.
 */
export function ruler({ knob, say, turned, letGo, five, back, choose }) {
  let its = { value: knob.tested ?? knob.low }, told = '', offered = '', beyond = null, room = 0
  const line = scale({
    knob,
    moved(value) { beyond = null; its = { ...its, value, held: true, by: '', why: '', brought: '' }; line.was(last()); write(); label(); turned(value, { still: true }) },
    rested() { turned(its.value, { still: false }); letGo(); label() }
  })
  const go = value => { beyond = null; its = { ...its, value, held: true, by: '', why: '', brought: '' }; line.show(value, last()); write(); label(); turned(value, { still: false }); letGo() }
  const number = field({ knob, typed: go, nudge: line.nudge, beyond(end) { beyond = end; label() } })
  const title = knob.title && (choose ? button('knob-title', choose, el('span', '', knob.title), sign('more')) : el('span', 'knob-title', knob.title))
  const why = el('span', 'knob-why'), try_ = five && button('knob-five', five), said = el('div', 'knob-said'), brought = el('div', 'knob-brought')
  const element = el('div', 'knob', el('div', 'knob-top', el('span', 'knob-name', knob.name), title, why, try_, number.element), line.element, said, brought)
  element.setAttribute('role', 'group')
  element.ariaLabel = line.element.ariaLabel

  const last = () => same(its.value, its.drawn) || its.drawn === undefined ? its.before : its.drawn

  function write() {
    element.classList.toggle('knob-held', Boolean(its.held))
    number.write(its.value)
    why.textContent = why.title = its.why ? [its.by, its.why].filter(Boolean).join(say('knobs.colon')) : ''
    why.hidden = !its.why
    brought.textContent = its.brought ?? ''
    if (try_) try_.hidden = Boolean(its.why) || its.five === false, offer()
  }
  /** The time is told where it fits beside the number. */
  function offer() {
    const state = JSON.stringify([its.five, room, say('knobs.try_five')])
    if (state === offered) return
    offered = state
    try_.textContent = its.five ? say('knobs.try_five.long', { time: its.five }) : say('knobs.try_five')
    if (!its.five || !room) return
    const top = element.firstChild.getBoundingClientRect(), over = number.element.getBoundingClientRect().right - top.right
    if (over * element.firstChild.offsetWidth / top.width > REACH + 1) try_.textContent = say('knobs.try_five')
  }

  /** Under the line stands what one can go back to, at its number. The ends and plain numbers fill what is free. */
  function label() {
    const was = last(), is = beyond !== null && same(beyond, its.value)
    const state = JSON.stringify([room, was, same(its.value, was), is, knob.tested])
    if (!room || state === told) return
    told = state
    const x = value => share(knob, value) * room, words = []
    const add = (value, text, act) => words.push({ value, firm: Boolean(act), element: act ? button('knob-word', act, text) : el('span', '', text) })
    const isThere = value => typeof value === 'number' && value >= knob.low - 1e-6 && value <= knob.high + 1e-6
    if (is) words.push({ value: beyond, firm: true, element: el('span', 'knob-reach', say(same(beyond, knob.low) ? 'knobs.least' : 'knobs.most', { value: plain(beyond) })) })
    if (isThere(was) && !same(was, its.value)) add(was, say('knobs.last', { value: worded(knob, was) }), () => same(its.value, its.drawn) && back ? back(knob, was) : go(was))
    if (isThere(knob.tested) && !words.some(word => same(word.value, knob.tested))) add(knob.tested, say('knobs.tested', { value: worded(knob, knob.tested) }), () => same(knob.tested, its.value) || go(knob.tested))
    const ends = knob.ends?.some(Boolean) ? knob.ends : null
    for (const [value, end] of [[knob.low, 0], [knob.high, 1]]) add(value, ends?.[end] || plain(value))
    if (!ends) for (const { value, tall } of ticks(knob, room)) if (tall && !same(value, knob.low) && !same(value, knob.high)) add(value, plain(value))
    said.replaceChildren(...words.map(word => word.element))
    standing(words.map(({ value, firm, element }) => ({ at: x(value), wide: element.offsetWidth, firm })), room).forEach((left, place) => left === null ? words[place].element.remove() : words[place].element.style.left = `${left.toFixed(1)}px`)
  }
  // asked for once, not at every move: in ComfyUI's page the answer costs more than the whole ruler
  new ResizeObserver(() => { room = said.offsetWidth; if (try_) offer(); label() }).observe(said)
  write()

  return {
    element, busy: () => line.busy() || number.isIn(),
    /** `value` now, `drawn` in the picture on top, `before` in the one under it, `held` by the person, `by` whom and `why`; `five`: `false` for not now, or how long it takes; `brought`: why it is not the value that stood there. */
    set(given) {
      if (line.busy()) { its = { ...its, drawn: given.drawn, before: given.before, five: given.five }; return }
      its = { ...given }
      line.show(its.value, last())
      write()
      label()
    }
  }
}
