/** Where the slip lies, as numbers only: at the top, at the bottom, or free. */
export const EDGE = 12, NEAR = 70, AXIS = 110

/** One place for windows of about one size. */
export const sizeName = (wide, high) => `${Math.round(wide / 200)}x${Math.round(high / 200)}`

/** Near the upper or the lower edge and near the middle it holds fast there, anywhere else it stays where it was let go, whole inside the window. */
export function settled({ left, top, wide, high }, window) {
  const middle = Math.abs(left + wide / 2 - window.wide / 2) < AXIS
  if (middle && top - window.top < NEAR) return { at: 'top' }
  if (middle && window.bottom - (top + high) < NEAR) return { at: 'bottom' }
  const inside = (value, low, most) => Math.min(Math.max(value, low), Math.max(low, most))
  const x = inside(left, EDGE, window.wide - wide - EDGE), y = inside(top, window.top, window.high - high - EDGE)
  // it is held by the edge that is nearer, so that it grows into the window when it opens
  return y + high / 2 > window.high / 2 ? { at: 'free', x: x + wide / 2, below: window.high - y - high } : { at: 'free', x: x + wide / 2, above: y }
}

/** The same place in a window that has another size now. */
export function laidIn(place, wide, window) {
  if (place.at !== 'free') return place
  const most = window.wide - wide - EDGE, left = Math.min(Math.max(place.x - wide / 2, EDGE), Math.max(EDGE, most)), room = window.high - 80
  return { ...place, left, ...'below' in place ? { below: Math.min(place.below, room) } : { above: Math.min(Math.max(place.above, window.top), room) } }
}
