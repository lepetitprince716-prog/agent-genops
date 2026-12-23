/** Which card somebody means. The rule stands in `cards/README.md`; `cards/test_wishes.py` measures the words with it. */
const NEAR = 24
const plain = words => words.normalize('NFKC').toLowerCase()
const known = new WeakMap()

/** The words of a wish stand in this order, close together. One in Latin letters stands alone, any other may stand inside a word. */
function pattern(wish) {
  const parts = plain(wish).split(/\s+/).map(part => {
    const letters = part.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    return /^[a-z0-9']+$/.test(part) ? `((?<![a-z0-9])${letters}(?![a-z0-9]))` : `(${letters})`
  })
  return new RegExp(parts.join(`.{0,${NEAR}}?`), 'd')
}

function patterns(card) {
  if (!known.has(card.wishes)) known.set(card.wishes, Object.values(card.wishes).flat().map(pattern))
  return known.get(card.wishes)
}

function covered(card, said) {
  const letters = new Set()
  for (const wish of card.wishes ? patterns(card) : []) {
    for (const [from, to] of wish.exec(said)?.indices.slice(1) ?? []) for (let at = from; at < to; at++) letters.add(at)
  }
  return letters.size
}

/** The card whose wishes cover most of what was said, if one covers more than every other. */
export function best(said, cards) {
  const words = plain(said)
  const [first, second] = cards.map(card => ({ card, letters: covered(card, words) })).sort((one, other) => other.letters - one.letters)
  return first?.letters > (second?.letters ?? 0) ? first.card : null
}
