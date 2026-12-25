/** A print: its white edge, the line for the words at its foot, what lies between its pictures and between two prints. */
export const PRINT = { edge: 8, foot: 36, inside: 6, between: 22 }
const FOUR = 4, SMALLEST = 72, WIDEST = 12, NEAR = 40
/** How far a row may be from the height that was aimed at, the last one and those of four at a glance less than the others, and how small the pictures of a long press are beside them. */
const MOST = 1.6, LAST = 1.15, TALLER = 1.25, LEAST = .62, MANY = .56
/** Of two rows that are equally far from it the one with the larger pictures. */
const BOLD = 1.15
/** With four at a glance a row is so high for its width, and two by two they have to be so much larger than in one line. */
const SHAPE = .55, LARGER = 1.35
/** So much of a picture tells what it shows. */
const SEEN = .55

/** A print whose pictures and what lies between them are `high` together is `share * high + rest` wide. */
function shapeOf({ ratio, pictures }, across) {
  const down = Math.ceil(pictures / across), share = across * ratio / down
  return { across, down, ratio, share, rest: 2 * PRINT.edge + PRINT.inside * (across - 1) - share * PRINT.inside * (down - 1) }
}

/** Too many pictures for one line: as many lines as leave them near the height they should have, and best all of them full. */
function alone({ ratio, pictures }, aim, wide) {
  const wanted = aim * (pictures > FOUR ? MANY : 1), far = one => Math.abs(Math.log(one.size / ratio / wanted)) + (one.across - pictures % one.across) % one.across / one.across * .5
  return Array.from({ length: Math.min(pictures, WIDEST) - 1 }, (_, place) => ({ across: place + 2, size: Math.floor((wide - 2 * PRINT.edge + PRINT.inside) / (place + 2) - PRINT.inside) })).reduce((one, other) => far(other) < far(one) ? other : one)
}

/** The four that are to be seen, as large as the window lets them be. */
function four({ ratio }, wide, high) {
  const [line, block] = [FOUR, FOUR / 2].map(across => {
    const down = FOUR / across
    return { across, size: Math.floor(Math.min((wide - 2 * PRINT.edge + PRINT.inside) / across - PRINT.inside, (high - PRINT.edge - PRINT.foot - PRINT.inside * (down - 1)) / down * ratio)) }
  })
  return block.size > line.size * LARGER ? block : line
}

/** The rows for pictures that are to be `aim` high: a full row takes the height with which it ends at the edge. */
function laid(presses, count, wide, high, aim) {
  const all = [], lying = presses.map(one => shapeOf(one, one.pictures))
  const isAlone = place => presses[place].pictures > FOUR || count === FOUR && presses[place].pictures === FOUR
  /** How high the pictures from `first` to `last` are when they fill a row by themselves. */
  const fills = (first, last) => {
    const row = lying.slice(first, last)
    return (wide - PRINT.between * (row.length - 1) - row.reduce((sum, { rest }) => sum + rest, 0)) / row.reduce((sum, { share }) => sum + share, 0)
  }
  const lay = row => {
    const taken = row.reduce((sum, one) => sum + widthOf(one), PRINT.between * (row.length - 1))
    all.push(...row.map(({ across, size }, place) => ({ across, size, left: place === row.length - 1 ? Math.max(0, Math.floor(wide - taken)) : 0, ends: place === row.length - 1 })))
  }
  for (let first = 0; first < presses.length;) {
    const { pictures } = presses[first]
    if (isAlone(first) || pictures > 1 && fills(first, first + 1) < aim * LEAST) { lay([pictures === FOUR && isAlone(first) ? four(presses[first], wide, high) : alone(presses[first], aim, wide)]); first++; continue }
    let last = first + 1
    while (last < presses.length && !isAlone(last) && fills(first, last) > aim) last++
    if (last > first + 1 && aim / fills(first, last) * BOLD > fills(first, last - 1) / aim) last--
    const tall = Math.min(fills(first, last), aim * (count === FOUR ? first ? TALLER : 1 : last === presses.length ? LAST : MOST))
    lay(lying.slice(first, last).map(({ across, down, ratio }) => ({ across, size: Math.floor((tall - PRINT.inside * (down - 1)) / down * ratio) })))
    first = last
  }
  return all
}

/** How many pictures stand in a window that is `high`. */
function seen(presses, lying, high) {
  let top = 0, count = 0
  for (const [place, { across, size, ends }] of lying.entries()) {
    const { ratio, pictures } = presses[place], tall = size / ratio, down = Math.ceil(pictures / across)
    for (let line = 0; line < down; line++) if (top + PRINT.edge + line * (tall + PRINT.inside) + tall * SEEN <= high) count += Math.min(across, pictures - line * across)
    if (ends) top += down * (tall + PRINT.inside) - PRINT.inside + PRINT.edge + PRINT.foot + PRINT.between
  }
  return count
}

/**
 * Prints lie in rows, and everything in one row is equally high, so that wide and tall pictures leave no holes between them.
 * `presses` are `{ ratio, pictures }` from the newest on, `count` how many pictures are to be seen at a glance: with four of them one row in a wide window and more in a tall one,
 * with more of them as few rows as show so many. A row that is full stays as it is when more of them come at the end.
 */
export function inRows(presses, count, wide, high) {
  if (!presses.length) return []
  const near = presses.slice(0, NEAR), of = rows => Math.max(SMALLEST, (high - PRINT.between * (rows - 1)) / rows - PRINT.edge - PRINT.foot), first = Math.max(1, Math.round(high / wide / SHAPE))
  let rows = first
  if (count > FOUR) while (of(rows + 1) > SMALLEST && seen(near, laid(near, count, wide, high, of(rows)), high) < count) rows++
  return laid(presses, count, wide, high, of(rows))
}

/** The width of one print. */
export const widthOf = ({ across, size }) => across * size + PRINT.inside * (across - 1) + 2 * PRINT.edge
