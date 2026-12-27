/** Which drafts lie side by side next. It follows from the rating alone, so a page that was closed goes on where it was. */
const FOUR = 4, OWN_WORDS = 3

const without = (numbers, one) => numbers.filter(number => number !== one)
const out = rating => new Set(rating.passed.flat())
const unseen = ({ drafts, rating }) => drafts.filter(({ number }) => !rating.kept.includes(number) && !out(rating).has(number))
/** The kept ones that lost to nobody yet. The one that won last stands at the end. */
const alive = rating => rating.kept.filter(number => !out(rating).has(number))

function likeness(one, other) {
  const shared = (one.parts ?? []).filter((part, place) => part && part === other.parts?.[place]).length
  return shared + (one.prompt === other.prompt ? OWN_WORDS : 0)
}

/** Spread so that those alike do not meet: whoever has two loved ones in one group loses one. While more are coming only full groups count. */
function spread(drafts, coming) {
  const groups = Array.from({ length: Math[coming ? 'floor' : 'ceil'](drafts.length / FOUR) }, () => [])
  for (const draft of drafts) {
    const cost = group => group.reduce((sum, other) => sum + likeness(draft, other), 0)
    groups.filter(group => group.length < FOUR).sort((one, other) => cost(one) - cost(other) || one.length - other.length)[0]?.push(draft)
  }
  return groups
}

/** The numbers to choose from, `[]` when all is decided, or null while more have to arrive. `wall`: `{ drafts: [{ number, parts, prompt }], rating, coming }`, coming being how many are still drawn. */
export function group(wall) {
  const left = unseen(wall)
  if (wall.coming && left.length < FOUR) return null
  if (left.length) return spread(left, wall.coming)[0].map(({ number }) => number)
  const rest = alive(wall.rating)
  return rest.length > 1 ? rest.slice(0, FOUR) : []
}

/** Whether the kept ones meet each other now. */
export const isLater = wall => !wall.coming && !unseen(wall).length

/** The rating after a touch. Number 0 takes none of them. */
export function chosen(wall, lying, number) {
  const { rating } = wall, lost = without(lying, number)
  const now = { kept: number ? [...without(rating.kept, number), number] : rating.kept, passed: lost.length ? [...rating.passed, lost] : rating.passed }
  const ends = group({ ...wall, rating: { ...rating, ...now } })?.length === 0
  return { ...now, best: ends ? alive({ ...rating, ...now })[0] ?? 0 : 0 }
}

export const broughtBack = (rating, number) => ({ best: 0, kept: [...without(rating.kept, number), number], passed: rating.passed.map(group => without(group, number)).filter(group => group.length) })

/** How many touches until one is left. */
export function touches(wall) {
  const now = Math.ceil((unseen(wall).length + wall.coming) / FOUR)
  return now + Math.ceil(Math.max(alive(wall.rating).length + now - 1, 0) / (FOUR - 1))
}

export const isGone = (rating, number) => out(rating).has(number)
