/** How an arrow lies between two sheets, `{ left, top, right, bottom, edges }`. `edges` is how far the stack under a sheet looks out at its right and below. */
const AWAY = 10, SHORTEST = 12, CORNER = 24, NARROW = 120, INSET = 90
const TURNED = { right: [0, 1, 0], down: [90, 0, 1], left: [180, -1, 0], up: [-90, 0, -1] }
const middle = (low, high) => (low + high) / 2

/** From edge to edge at the middle of what both share, or at the height `came` of the arrow that leads into the first one, so that a row reads as one line.
 *  Sheets that share nothing get a calm curve. Sheets that lie on each other, or around a corner in a narrow gutter behind, get nothing. */
export function way(from, to, came) {
  const top = Math.max(from.top, to.top), bottom = Math.min(from.bottom, to.bottom), left = Math.max(from.left, to.left), right = Math.min(from.right, to.right)
  const beside = bottom - top > SHORTEST, below = right - left > SHORTEST
  const y = came > top + CORNER && came < bottom - CORNER ? came : middle(top, bottom)
  if (beside && to.left >= from.right) return straight('right', from.right + from.edges, y, to.left - from.right - from.edges)
  if (beside && to.right <= from.left) return straight('left', from.left, y, from.left - to.right - to.edges)
  if (below && to.top >= from.bottom) return straight('down', middle(left, right), from.bottom + from.edges, to.top - from.bottom - from.edges)
  if (below && to.bottom <= from.top) return straight('up', middle(left, right), from.top, from.top - to.bottom - to.edges)
  if (beside && below) return null
  return curved(from, to)
}

function straight(to, x, y, gap) {
  const away = Math.min(AWAY, Math.max(0, (gap - SHORTEST) / 2)), long = Math.max(gap - 2 * away, 1), [turn, across, down] = TURNED[to]
  const small = Math.min(1, Math.max(.6, long / 20))
  const shake = Math.sin(x * 12.9 + y * 78.2) * .9
  return {
    x: x + across * away, y: y + down * away, end: [across * long, down * long], turn, plain: true, wide: 5 * small,
    shaft: `M0 0C${long * .3} ${shake} ${long * .7} ${-shake} ${long} 0`, head: `M${long - 10.5 * small} ${-9 * small}L${long} 0L${long - 9.5 * small} ${9.5 * small}`,
  }
}

function curved(from, to) {
  const back = to.right <= from.left, side = back ? -1 : 1
  let x = back ? from.left - AWAY : from.right + from.edges + AWAY, y = middle(from.top, from.bottom)
  let wide = (back ? to.right + to.edges + AWAY : to.left - AWAY) - x, high = middle(to.top, to.bottom) - y, bend = [wide / 2, 0, wide / 2, high]
  // Around the corner into the column before, with a finger's breadth between all of them, there is no way one could follow.
  if (back && -wide < NARROW) return null
  if (!back && wide < NARROW) {
    const over = from.bottom <= to.top + SHORTEST
    x = from.right - Math.min(INSET, (from.right - from.left) / 2)
    y = over ? from.bottom + from.edges + AWAY : from.top - AWAY
    wide = to.left - AWAY - x
    high = (over ? to.top + Math.min(INSET, (to.bottom - to.top) / 2) : to.bottom - Math.min(INSET, (to.bottom - to.top) / 2)) - y
    bend = [0, high * .7, wide * .3, high]
  }
  return {
    x, y, end: [wide, high], bend, turn: 0, plain: false,
    shaft: `M0 0C${bend} ${wide} ${high}`, head: `M${wide - side * 10.5} ${high - 9}L${wide} ${high}L${wide - side * 9.5} ${high + 9.5}`,
  }
}

/** Out at the side and up or down into the other: for a sheet that has another one between itself and the gutter. Null where there is no room to turn. */
export function hook(from, to) {
  const x = from.right + from.edges + AWAY, y = middle(from.top, from.bottom), up = to.bottom <= y, end = up ? to.bottom + to.edges + AWAY : to.top - AWAY
  const wide = to.left + Math.min(INSET, (to.right - to.left) / 2) - x, high = end - y, side = up ? -1 : 1
  if (wide < CORNER || high * side < SHORTEST) return null
  const bend = [wide * .6, 0, wide, high * .3]
  return { x, y, end: [wide, high], bend, turn: 0, plain: false, shaft: `M0 0C${bend} ${wide} ${high}`, head: `M${wide - 9} ${high - side * 10.5}L${wide} ${high}L${wide + 9.5} ${high - side * 9.5}` }
}

/** The same way without its head, where it lies on the table. */
export const traced = ({ x, y, end: [wide, high], plain, bend }) =>
  plain ? `M${x} ${y}L${x + wide} ${y + high}` : `M${x} ${y}C${x + bend[0]} ${y + bend[1]} ${x + bend[2]} ${y + bend[3]} ${x + wide} ${y + high}`

/** Whether no other sheet lies in the way. */
export const clear = ({ x, y, end: [wide, high] }, boxes, but) => ![...boxes].some(([id, box]) => !but.includes(id)
  && Math.max(x, x + wide) > box.left && Math.min(x, x + wide) < box.right && Math.max(y, y + high) > box.top && Math.min(y, y + high) < box.bottom)
