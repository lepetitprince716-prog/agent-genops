/** Where things lie on a ruler and in the strip of five. Only numbers, so that it can be tested without a page. */
const NEAR = 1e-6
export const within = (value, low, high) => Math.min(high, Math.max(low, value))
export const same = (one, other) => one === other || typeof one === 'number' && typeof other === 'number' && Math.abs(one - other) < NEAR * Math.min(1, Math.max(Math.abs(one), Math.abs(other)) || 1)

const isTiny = value => value !== 0 && Math.abs(value) < .001
const clean = value => Number(isTiny(value) ? value.toPrecision(3) : value.toFixed(6))
const places = value => (String(clean(value)).split('.')[1] ?? '').length

/** As many digits as the steps have, more when somebody typed more. */
export const worded = ({ step = 1 }, value) => typeof value !== 'number' ? String(value ?? '') : isTiny(value) ? value.toExponential() : value.toFixed(Math.max(places(step), places(value)))
export const plain = value => typeof value !== 'number' ? String(value ?? '') : isTiny(value) ? value.toExponential() : String(clean(value))

export const kept = ({ low, high }, value) => clean(within(value, low, high))
/** Two digits are as fine as a hand can put a value on a scale that grows. */
const fine = value => 10 ** (Math.floor(Math.log10(value) + NEAR) - 1)
export const snapped = ({ low, high, step, grows }, value) => {
  const its = within(value, low, high), by = grows ? Math.max(step ?? 0, fine(its)) : step, from = grows ? 0 : low
  return clean(within(from + Math.round((its - from) / by) * by, low, high))
}
export const nudged = (knob, value, steps) => snapped(knob, value + steps * (knob.grows ? Math.max(knob.step ?? 0, fine(value)) : knob.step))

/** Where a value lies, 0 to 1. With `grows` the same way always means the same factor, for ranges such as 1 to 200. */
export const share = ({ low, high, grows }, value) => grows ? Math.log(value / low) / Math.log(high / low) : (value - low) / (high - low)
export const valueAt = ({ low, high, grows }, share) => grows ? low * (high / low) ** share : low + share * (high - low)

/** `[{ value, tall }]`: a mark only where a value can lie, the tall ones at round numbers. `closest` is the least room between two marks. */
export function ticks({ low, high, step, grows }, wide, closest = 14) {
  if (grows) return growing({ low, high, step }, wide, closest)
  // sizes of pictures go by doublings and not by tens
  if (step >= 32 && Number.isInteger(Math.log2(step))) return Array.from({ length: Math.floor((high - low) / step) + 1 }, (_, place) => low + place * step).map(value => ({ value, tall: value % (4 * step) === 0 }))
  const range = high - low, power = 10 ** Math.floor(Math.log10(range / 5) + NEAR), tall = [1, 2, 5, 10].map(by => by * power).find(by => by >= step - NEAR && range / by <= 5 + NEAR) ?? range
  const small = [10, 5, 4, 2].map(parts => tall / parts).find(by => Math.abs(by / step - Math.round(by / step)) < NEAR && by / range * wide >= closest) ?? tall
  const first = Math.ceil(low / small - NEAR), last = Math.floor(high / small + NEAR)
  return Array.from({ length: last - first + 1 }, (_, place) => clean((first + place) * small)).map(value => ({ value, tall: same(value / tall, Math.round(value / tall)) }))
}

/** Doublings where the range is made of them, else round numbers with the ones between as far as there is room. */
function growing({ low, high, step = 0 }, wide, closest) {
  const doublings = Math.log2(high / low), x = value => share({ low, high, grows: true }, value) * wide
  if (same(doublings, Math.round(doublings))) return Array.from({ length: Math.round(doublings) + 1 }, (_, place) => ({ value: low * 2 ** place, tall: true }))
  const decades = Math.log10(high / low), round = decades > 2.5 ? [1] : [1, 2, 5], found = []
  for (let power = Math.floor(Math.log10(low) + NEAR); power <= Math.log10(high) + NEAR; power++) for (let by = 1; by < 10; by++) {
    const value = clean(by * 10 ** power)
    if (value >= low - NEAR * low && value <= high * (1 + NEAR) && (!step || same(value / step, Math.round(value / step)))) found.push({ value, tall: round.includes(by) })
  }
  const stand = found.filter(mark => mark.tall)
  for (const mark of found) if (!mark.tall && stand.every(other => Math.abs(x(other.value) - x(mark.value)) >= closest / 2)) stand.push(mark)
  return stand.sort((one, other) => one.value - other.value)
}

/** Words that stand at their numbers. `words` are `[{ at, wide }]` from 0 to `room`; what is `firm` always stands and moves aside, the others only where they find room.
 *  Returns the left edge of each, `null` for what has none. */
export function standing(words, room, gap = 10) {
  const firm = words.map((word, place) => ({ ...word, place, left: within(word.at - word.wide / 2, 0, room - word.wide) })).filter(word => word.firm).sort((one, other) => one.at - other.at)
  for (let place = 1; place < firm.length; place++) {
    const over = firm[place - 1].left + firm[place - 1].wide + gap - firm[place].left
    if (over > 0) firm[place].left += over / 2, firm[place - 1].left -= over / 2
  }
  for (let place = 0, from = 0; place < firm.length; place++) firm[place].left = Math.max(firm[place].left, from), from = firm[place].left + firm[place].wide + gap
  for (let place = firm.length - 1, to = room; place >= 0; place--) firm[place].left = Math.min(firm[place].left, to - firm[place].wide), to = firm[place].left - gap
  const lies = new Map(firm.map(word => [word.place, word]))
  words.forEach((word, place) => {
    if (word.firm) return
    const left = within(word.at - word.wide / 2, 0, room - word.wide)
    if ([...lies.values()].every(other => left >= other.left + other.wide + gap || left + word.wide + gap <= other.left)) lies.set(place, { ...word, left })
  })
  return words.map((_, place) => lies.get(place)?.left ?? null)
}

/** The strip of five. Every band reaches half way to its neighbours, and the ruler on its edge has the same places, so that a value always lies above its own picture.
 *  Where values lie close together the ruler is stretched there, and no band is narrower than `least` of an even share. */
export function strip(values, room, { low = -Infinity, high = Infinity, least = .7 } = {}) {
  const count = values.length, half = place => count > 1 ? (values[place + 1] - values[place]) / 2 : .5
  const edges = [values[0] - half(0), ...values.slice(1).map((value, place) => value - half(place)), values[count - 1] + half(Math.max(0, count - 2))]
  const narrow = room / count * least, wide = edges.slice(1).map((edge, place) => edge - edges[place]), total = edges[count] - edges[0]
  let widths = wide.map(part => part / total * room)
  for (let turn = 0; turn < count; turn++) {
    const tight = widths.map(width => width <= narrow + NEAR), free = wide.reduce((sum, part, place) => sum + (tight[place] ? 0 : part), 0), left = room - narrow * tight.filter(Boolean).length
    if (!tight.some(Boolean) || !free) break
    widths = wide.map((part, place) => tight[place] ? narrow : part / free * left)
  }
  const at = [0]
  for (const width of widths) at.push(at.at(-1) + width)
  at[count] = room
  const band = (value, from) => { const next = from.findIndex((edge, place) => place && value < edge); return next < 0 ? count - 1 : next - 1 }
  const between = (value, from, to) => {
    const one = band(value, from)
    return to[one] + (value - from[one]) / (from[one + 1] - from[one]) * (to[one + 1] - to[one])
  }
  const x = value => between(value, edges, at)
  return {
    bands: values.map((value, place) => ({ value, left: at[place], wide: at[place + 1] - at[place], at: x(value) })),
    x, value: x => clean(between(x, at, edges)), from: x(Math.max(low, edges[0])), to: x(Math.min(high, edges[count])), low: clean(Math.max(low, edges[0])), high: clean(Math.min(high, edges[count])),
    of: value => band(value, edges)
  }
}

/** Five even values between two that somebody typed. The recommended one takes the place of its nearest. */
export function finer(from, to, { low, high, step, tested }) {
  const [one, other] = [kept({ low, high }, Math.min(from, to)), kept({ low, high }, Math.max(from, to))], fine = (other - one) / 4 >= 2 * step || Number.isInteger(step) ? step : step / 10
  const five = [0, 1, 2, 3, 4].map(part => one + (other - one) * part / 4).map(value => clean(Math.round(value / fine) * fine))
  if (tested > one && tested < other && !five.some(value => same(value, tested))) five[five.reduce((best, value, place) => Math.abs(value - tested) < Math.abs(five[best] - tested) ? place : best, 1)] = tested
  return [...new Set(five)]
}

/** How the picture lies in a band: as high as the strip times `zoom`, its place `x`, `y` (0 to 1) in the middle of the band, never past its own edge. */
export function laid({ wide, high, ratio, zoom = 1, x, y }) {
  const height = Math.max(high, wide / ratio) * zoom, width = height * ratio
  return { width, height, left: within(wide / 2 - x * width, wide - width, 0), top: within(high / 2 - y * height, high - height, 0) }
}
