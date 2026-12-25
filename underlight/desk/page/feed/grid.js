export const GAP = 8
export const MARGIN = 30
export const PAD = 12
export const BETWEEN = 24
/** The least the words need, beside the pictures or in a line below them, and the most they are given beside them. */
export const WORDS = { beside: 230, below: 36, two: 46, twice: 72, most: 400 }
/** A line below a press has room for its sentence and the acts, or the sentence stands over them. */
const NARROW = 540
export const highOf = (words, press) => words === 'beside' ? 0 : press < NARROW ? WORDS.twice : WORDS.below
/** Between the pictures and the words beside them. */
export const APART = 26
const FOUR = 4, NEAR = 1.1
/** On a phone two pictures lie side by side, four where sixteen are to be seen, and the words are below them. */
export const THIN = 520

/**
 * How large pictures lie when `count` whole ones are to fit a window of `wide` by `high`, four of one press staying together.
 * `across` pictures of a press in one line, `inRow` presses beside each other, and the words of a press beside its pictures or below them.
 */
export function arranged(count, ratio, wide, high) {
  const presses = count / FOUR, all = [], thin = wide < THIN
  for (const words of thin ? ['below'] : ['beside', 'below']) for (const across of thin ? [presses > 2 ? 4 : 2] : [1, 2, 4]) for (let inRow = 1; inRow <= (thin || words === 'beside' || across < FOUR ? 1 : presses); inRow++) {
    const rows = Math.ceil(presses / inRow), beside = words === 'beside'
    const room = (wide - BETWEEN * (inRow - 1)) / inRow - 2 * PAD - (beside ? WORDS.beside + APART : 0), down = (high - BETWEEN * (rows - 1)) / rows - PAD
    const under = beside ? 0 : highOf(words, room)
    all.push({ across, inRow, words, size: Math.floor(Math.min((room - GAP * (across - 1)) / across, ((down - under) / (FOUR / across) - MARGIN) * ratio)) })
  }
  const best = all.reduce((one, other) => other.size > one.size ? other : one), beside = all.filter(one => one.words === 'beside').reduce((one, other) => other.size > one.size ? other : one, { size: 0 })
  const its = beside.size * NEAR >= best.size ? beside : best
  return { ...its, size: Math.max(its.size, 40) }
}

/** A press of one or two pictures has a view to itself as well: they lie larger, on paper that ends where they end, and the words get what is left. */
export function arrangedFew(pictures, ratio, wide, high) {
  const down = (high * FEW - MARGIN - PAD) * ratio, sizeIn = room => Math.floor(Math.min((room - 2 * PAD - GAP * (pictures - 1)) / pictures, down)), beside = sizeIn(wide - WORDS.beside - APART), below = sizeIn(wide)
  const its = beside * pictures > wide * .4 ? { words: 'beside', size: beside } : { words: 'below', size: below }
  return { across: pictures, inRow: 1, ...its }
}
const FEW = .74

/** With 8 or 16 at a glance everything lies in columns of one width: a press takes as many as it has pictures, and presses share a row as long as they fit. */
export const SPREAD = { between: 14, rows: 26, close: 6, signs: 760, short: 400 }
export function columns(count, ratio, wide, high) {
  // on a phone four lie side by side, and with 16 the pictures alone
  if (wide < THIN) return { cols: FOUR, size: Math.floor((wide - SPREAD.between * (FOUR - 1)) / FOUR), alone: count > 8 }
  const all = [4, 8].map(cols => {
    const rows = Math.ceil(count / cols)
    return { cols, size: Math.floor(Math.min((wide - SPREAD.between * (cols - 1)) / cols, ((high - SPREAD.rows * (rows - 1)) / rows - MARGIN - WORDS.below) * ratio)) }
  })
  const best = all.reduce((one, other) => other.size > one.size ? other : one)
  return { ...best, size: Math.max(best.size, 40) }
}
export const taking = ({ cols, size, alone = false }, pictures) => ({ cols, size, alone, across: Math.min(cols, pictures > FOUR ? cols : pictures), words: 'below', gap: SPREAD.between, pad: 0 })

/** The width of the pictures of one press. */
export const widthOf = ({ across, size, gap = GAP }) => across * size + gap * (across - 1)
