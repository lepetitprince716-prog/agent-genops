import { field, scale } from './ruler.js'

/**
 * The same ruler in one low row, for tools that lie on a picture: a name, the line, the number. The dot is where the value was given; away from there it is
 * the person's and yellow, and a touch on the name, or a double click, gives it back. `ends` are the words at both sides, or none. `turned(value)` follows the hand;
 * `set(value, given)` puts it there from outside. `unit` stands behind the number, which has so many `digits`. `rested(value)` comes once when the hand is off. With `letGo`, giving it back is told there,
 * and `set(value, given, held)` says whose it is. `sided` is for a range around 0 whose name tells the side: the number has no minus, and a typed one stays on its side. In a shadow root `knobs.css` has to be linked too.
 */
export function slim({ name, back, ends, low, high, turned, rested, unit = '', digits = 2, letGo, sided = false }) {
  const knob = { id: name, name, low, high, step: 10 ** -digits, tested: low }, fine = 10 ** digits, rounded = value => Math.round(value * fine) / fine
  let now = low, start = low
  const giveBack = () => letGo ? letGo() : turn(start)
  const line = scale({ knob, slim: true, moved: turn, rested: () => rested?.(now), back: giveBack })
  const number = field({ knob, typed(value) { turn(sided && now < 0 ? -value : value); rested?.(now) }, nudge: line.nudge, name: 'number', says: value => (sided ? Math.abs(value) : value).toFixed(digits) + (unit && (unit === '°' ? unit : ` ${unit}`)) })
  number.input.style.width = ''
  const title = Object.assign(document.createElement('button'), { type: 'button', className: 'name', textContent: name, onclick: giveBack }), row = document.createElement('span')
  row.className = 'line'
  row.append(line.element, ...(ends ?? []).map(end => Object.assign(document.createElement('span'), { className: 'end', textContent: end })))
  const element = document.createElement('div')
  element.append(title, row, number.element)
  element.className = 'ruler knob-slim'

  function set(value, given = start, held = false) {
    start = knob.tested = rounded(given)
    now = rounded(Math.min(high, Math.max(low, value))) || 0
    const mine = held || !letGo && now !== start
    element.classList.toggle('yours', mine)
    element.classList.toggle('knob-held', mine)
    title.disabled = !mine
    title.title = mine ? back : ''
    line.show(now)
    if (sided) line.element.ariaValueText = `${Math.abs(now)}${unit === '°' ? '' : ' '}${unit}`
    if (ends) line.element.ariaValueText = `${now} (${ends[now < (low + high) / 2 ? 0 : 1]})`
    number.write(now)
  }
  function turn(value) {
    const before = now
    set(value, start, Boolean(letGo))
    if (now !== before) turned(now)
  }
  return { element, set, busy: () => line.busy() || number.isIn() }
}
