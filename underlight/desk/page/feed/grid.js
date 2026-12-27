const FOUR = 4, SMALLEST = 72, WIDEST = 12, NEAR = 40
/** How far a row may be from the height that was aimed at, the last one less than the others, and how small the pictures of a long press are beside them. */
const MOST = 1.4, LAST = 1.15, FILLS = 1.6, LOW = .6, LEAST = .62, MANY = .56
/** Of two rows that are equally far from it the one with the larger pictures. */
const BOLD = 1.15
/** With four at a glance a row is so high for its width, and two by two they have to be so much larger than in one line. */
const SHAPE = .55, LARGER = 1.35
/** So much of a picture tells what it shows. */
const SEEN = .55
const NEARLY = 1.12

const downOf = ({ pictures }, across) => Math.ceil(pictures / across)
/** The width of a print with so many pictures beside each other, each `size` wide. */
const widthOf = ({ across, size }, { edge, inside }) => across * size + inside * (across - 1) + 2 * edge

/** A print whose pictures and what lies between them are `high` together is `share * high + rest` wide. */
function shapeOf(one, across, { edge, inside }) {
  const down = downOf(one, across), share = across * one.ratio / down
  return { across, down, share, rest: 2 * edge + inside * (across - 1) - share * inside * (down - 1) }
}

/** Too many pictures for one line: as many lines as leave them near the height they should have, and best all of them full. */
function alone({ ratio, pictures }, aim, { wide, edge, inside }) {
  const wanted = aim * (pictures > FOUR ? MANY : 1), far = one => Math.abs(Math.log(one.size / ratio / wanted)) + (one.across - pictures % one.across) % one.across / one.across * .5
  return Array.from({ length: Math.min(pictures, WIDEST) - 1 }, (_, place) => ({ across: place + 2, size: Math.floor((wide - 2 * edge + inside) / (place + 2) - inside) })).reduce((one, other) => far(other) < far(one) ? other : one)
}

/** The four that are to be seen, as large as the window lets them be. */
function four({ ratio }, { wide, high, edge, foot, inside }) {
  const [line, block] = [FOUR, FOUR / 2].map(across => {
    const down = FOUR / across
    return { across, size: Math.floor(Math.min((wide - 2 * edge + inside) / across - inside, ((high - edge - foot - inside * (down - 1)) / down) * ratio)) }
  })
  return block.size > line.size * LARGER ? block : line
}

/** With four at a glance single pictures lie as those of one press do: as many in a row, and as high. `from` is where the row begins. */
function row(presses, from, table) {
  const { wide, high, edge, foot, between } = table, near = presses.slice(from, from + FOUR), next = near.findIndex(({ pictures }) => pictures >= FOUR), single = next < 0 ? near : near.slice(0, next)
  const ratio = single.reduce((sum, one) => sum + one.ratio, 0) / single.length, across = four({ ratio }, table).across
  let last = 0, count = 0
  while (last < single.length && count + single[last].pictures <= across) count += single[last++].pictures
  return { last: from + Math.max(1, last), lacks: Math.max(0, across - count), ratio, tall: high - edge - foot, room: wide + between }
}

/** The rows for pictures that are to be `aim` high: a full row takes the height with which it ends at the edge. */
function laid(presses, aim, table) {
  const { count, wide, edge, foot, inside, between } = table, all = [], lying = presses.map(one => shapeOf(one, one.pictures, table))
  const isAlone = place => presses[place].pictures > FOUR || count === FOUR && presses[place].pictures === FOUR
  /** How high the pictures from `first` to `last` are when they fill a row by themselves. */
  const fills = (first, last) => {
    const row = lying.slice(first, last)
    return (wide - between * (row.length - 1) - row.reduce((sum, { rest }) => sum + rest, 0)) / row.reduce((sum, { share }) => sum + share, 0)
  }
  /** The newest press is seen whole. An older one that almost reaches the edge reaches it. */
  const whole = (first, its) => {
    const size = Math.floor((wide - 2 * edge + inside) / its.across - inside)
    return first && size <= its.size * NEARLY ? { ...its, size } : its
  }
  const lay = (first, row) => {
    const taken = row.reduce((sum, one) => sum + widthOf(one, table), between * (row.length - 1))
    all.push(...row.map((one, place) => {
      const its = presses[first + place], isLast = place === row.length - 1
      return { ...one, ratio: its.ratio, width: widthOf(one, table), high: Math.round(downOf(its, one.across) * (one.size / its.ratio + inside) - inside + edge + foot), left: isLast ? Math.max(0, Math.floor(wide - taken)) : 0, ends: isLast }
    }))
  }
  for (let first = 0; first < presses.length;) {
    const { pictures } = presses[first]
    if (isAlone(first) || pictures > 1 && fills(first, first + 1) < aim * LEAST) { lay(first, [pictures === FOUR && isAlone(first) ? whole(first, four(presses[first], table)) : alone(presses[first], aim, table)]); first++; continue }
    if (count === FOUR && presses.length > 1) {
      const its = row(presses, first, table), taken = lying.slice(first, its.last), share = taken.reduce((sum, one) => sum + one.share, 0), rest = taken.reduce((sum, one) => sum + one.rest, 0)
      const even = Math.min((its.room - between * (taken.length + its.lacks) - rest - its.lacks * 2 * edge) / (share + its.lacks * its.ratio), its.tall), full = fills(first, its.last)
      // a row that lacks one reaches the edge as long as its pictures do not grow far beyond the others
      const tall = full <= Math.min(its.tall, Math.max(even * FILLS, its.tall * LOW)) ? full : even
      lay(first, taken.map(({ across, down }, place) => ({ across, size: Math.floor((tall - inside * (down - 1)) / down * presses[first + place].ratio) })))
      first = its.last
      continue
    }
    let last = first + 1
    while (last < presses.length && !isAlone(last) && fills(first, last) > aim) last++
    if (last > first + 1 && aim / fills(first, last) * BOLD > fills(first, last - 1) / aim) last--
    const full = fills(first, last), most = count === FOUR ? 1 : last === presses.length ? LAST : MOST
    // what cannot reach the edge without growing too large keeps the height of the others
    const tall = full <= aim * most ? full : aim
    lay(first, lying.slice(first, last).map(({ across, down }, place) => ({ across, size: Math.floor((tall - inside * (down - 1)) / down * presses[first + place].ratio) })))
    first = last
  }
  return all
}

/** How many of the pictures can be seen before anything is moved. */
function seen(presses, lying, { high, edge, inside, between }) {
  let top = 0, count = 0
  for (const [place, one] of lying.entries()) {
    const { ratio, pictures } = presses[place], tall = one.size / ratio
    for (let line = 0; line < downOf(presses[place], one.across); line++) if (top + edge + line * (tall + inside) + tall * SEEN <= high) count += Math.min(one.across, pictures - line * one.across)
    if (one.ends) top += one.high + between
  }
  return count
}

/**
 * Presses lie in rows, and everything in one row is equally high, so that wide and tall pictures leave no holes between them.
 * `presses` are `{ ratio, pictures }` from the newest on. The `table` is `wide` and `high`, says how many pictures are to be seen at a glance (`count`), and brings the measures of a print, which are the skin's:
 * its `edge`, the `foot` for the words, what lies `inside` between its pictures and `between` two of them. With four at a glance there is one row in a wide window and more in a tall one,
 * with more of them as few rows as show so many. A row that is full stays as it is when more of them come at the end.
 */
export function inRows(presses, table) {
  if (!presses.length) return []
  const { count, wide, high, edge, foot, between } = table, near = presses.slice(0, NEAR), of = rows => Math.max(SMALLEST, (high - between * (rows - 1)) / rows - edge - foot)
  let rows = Math.max(1, Math.round(high / wide / SHAPE))
  if (count > FOUR) while (of(rows + 1) > SMALLEST && seen(near, laid(near, of(rows), table), table) < count) rows++
  return laid(presses, of(rows), table)
}
