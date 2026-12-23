/** How an arrow lies between two sheets, `{ left, top, right, bottom, edges }`. `edges` is how far the stack under a sheet looks out at its right and below. */
const AWAY = 10, SHORTEST = 12, CORNER = 24
const TURNED = { right: [0, 1, 0], down: [90, 0, 1], left: [180, -1, 0], up: [-90, 0, -1] }
const middle = (low, high) => (low + high) / 2

/** From edge to edge at the middle of what both share, or at the height `came` of the arrow that leads into the first one, so that a row reads as one line.
 *  Sheets that share nothing get a calm curve, and sheets that lie on each other get nothing. */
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
  const shake = Math.sin(x * 12.9 + y * 78.2) * .9
  return {
    x: x + across * away, y: y + down * away, end: [across * long, down * long], turn, plain: true,
    shaft: `M0 0C${long * .3} ${shake} ${long * .7} ${-shake} ${long} 0`, head: `M${long - 10.5} -9L${long} 0L${long - 9.5} 9.5`,
  }
}

function curved(from, to) {
  const back = to.right <= from.left, x = back ? from.left - AWAY : from.right + from.edges + AWAY, y = middle(from.top, from.bottom)
  const wide = (back ? to.right + to.edges + AWAY : to.left - AWAY) - x, high = middle(to.top, to.bottom) - y, side = back ? -1 : 1
  return {
    x, y, end: [wide, high], turn: 0, plain: false,
    shaft: `M0 0C${wide / 2} 0 ${wide / 2} ${high} ${wide} ${high}`, head: `M${wide - side * 10.5} ${high - 9}L${wide} ${high}L${wide - side * 9.5} ${high + 9.5}`,
  }
}

/** The same way without its head, where it lies on the table. */
export const traced = ({ x, y, end: [wide, high], plain }) =>
  plain ? `M${x} ${y}L${x + wide} ${y + high}` : `M${x} ${y}C${x + wide / 2} ${y} ${x + wide / 2} ${y + high} ${x + wide} ${y + high}`

/** Whether no other sheet lies in the way. */
export const clear = ({ x, y, end: [wide, high] }, boxes, but) => ![...boxes].some(([id, box]) => !but.includes(id)
  && Math.max(x, x + wide) > box.left && Math.min(x, x + wide) < box.right && Math.max(y, y + high) > box.top && Math.min(y, y + high) < box.bottom)
