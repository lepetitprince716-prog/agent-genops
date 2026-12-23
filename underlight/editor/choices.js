import { say } from './hub.js'
import { h, ring } from './signs.js'
import { heed, step, turn } from './said.js'
import { facts, widget } from './sheet.js'
import { markOf, front } from './table.js'

const LONG_SIDE = 28

/** The shapes of a picture. What an AI or the card chose is ringed in pencil, what the person chose lies on yellow. */
export const shapes = h('div', { className: 'ul-shapes', role: 'radiogroup' })

function offered() {
  const shape = facts()?.presets?.find(({ id }) => id === 'shape')
  return shape && Object.values(shape.options).every(({ values }) => Object.keys(values).every(widget)) ? shape : null
}

const chosen = ({ values }) => Object.entries(values).every(([name, value]) => widget(name).widget.value === value)

/** The person holds a value when they touched it before, or turned it since the sheet was laid. */
export function held(name) {
  const laid = facts(), mark = markOf(front()), was = laid?.free ?? mark?.free ?? mark?.settings ?? {}
  return Boolean(laid?.touched.includes(name)) || (name in was && widget(name) !== undefined && widget(name).widget.value !== was[name])
}

function choose(option) {
  for (const [name, value] of Object.entries(option.values)) turn(widget(name).widget, value)
  step()
}

/** A choice has no size before its sheet is seen, and another one in each language. */
const sized = new ResizeObserver(([{ target }]) => {
  target.querySelector('.ul-ring')?.remove()
  if (target.offsetWidth) target.prepend(ring(target.offsetWidth, target.offsetHeight, 11 + [...shapes.children].indexOf(target) * 17))
})

let drawn = ''
function show(now) {
  const shape = now && offered()
  shapes.hidden = !shape
  if (!shape) return drawn = ''
  const entries = Object.entries(shape.options), at = entries.findIndex(([, option]) => chosen(option))
  const mine = Object.keys(entries[0][1].values).some(held)
  const seen = JSON.stringify([shape, at, mine])
  if (seen === drawn) return
  const hadFocus = shapes.contains(document.activeElement)
  drawn = seen
  shapes.ariaLabel = shape.name
  shapes.replaceChildren(...entries.map(([id, option], i) => {
    const { width = 1, height = 1 } = option.values, long = LONG_SIDE / Math.max(width, height)
    const sign = h('i')
    Object.assign(sign.style, { width: `${Math.round(width * long)}px`, height: `${Math.round(height * long)}px` })
    const button = h('button', { type: 'button', role: 'radio', ariaChecked: i === at, tabIndex: i === Math.max(at, 0) ? 0 : -1, title: `${width} × ${height}`, onclick: () => choose(option) }, sign, h('span', {}, option.name))
    button.className = i === at ? (mine ? 'ul-opt ul-pick ul-you' : 'ul-opt ul-pick') : 'ul-opt'
    return button
  }))
  sized.disconnect()
  if (shapes.children[at]) sized.observe(shapes.children[at])
  if (hadFocus) shapes.children[Math.max(at, 0)].focus()
}

shapes.addEventListener('keydown', event => {
  const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
  if (!by) return
  event.preventDefault()
  const all = [...shapes.children], next = all[(all.indexOf(document.activeElement) + by + all.length) % all.length]
  next.focus()
  next.click()
})

heed(show)
