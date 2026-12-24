export const GAP = 8
export const MARGIN = 30
export const PAD = 12
export const BETWEEN = 24
/** The least the words need, beside the pictures or in a line below them, and the most they are given beside them. */
export const WORDS = { beside: 230, below: 36, twice: 72, most: 400 }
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

/** The width of the pictures of one press. */
export const widthOf = ({ across, size }) => across * size + GAP * (across - 1)
