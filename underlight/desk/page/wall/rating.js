import { act } from '../actions.js'
import { desk, nameOf, show } from '../state.js'
import { difference } from './difference.js'

/** What the person thinks of a wall. A touch counts at once and is written down behind it. */
const EMPTY = { best: 0, kept: [], passed: [], want: [], said: [] }
/** By the name of the version: the rating as this page shows it, and the changes nobody has written down yet. */
const unsaved = new Map()

/** The sheet is a new one after every news of it, so the version is looked up by its name. */
export const ratingOf = version => ({ ...EMPTY, ...desk.sheet.versions.find(({ id }) => id === version.id)?.rating, ...unsaved.get(nameOf(desk.sheet.id, version.id))?.shown })

/** `given` lists come whole. Only what differs is sent, so what an AI or another page wrote meanwhile stays. */
export async function rate(version, given) {
  const sheet = desk.sheet.id, name = nameOf(sheet, version.id), before = ratingOf(version), shown = { ...before, ...given }
  const change = difference(before, shown), its = unsaved.get(name)
  if (its) { Object.assign(its, { shown }).changes.push(change) } else unsaved.set(name, { shown, changes: [change] })
  show()
  if (its) return
  const { changes } = unsaved.get(name)
  while (changes.length) {
    const written = await act('rate_wall', { sheet, version: version.id, ...changes.shift() })
    if (!written) break
    for (const paper of [desk.sheet, desk.heard[sheet]]) {
      const its = paper?.id === sheet && paper.versions.find(other => other.id === version.id)
      if (its) its.rating = written.rating
    }
  }
  unsaved.delete(name)
  show()
}

export function keep(version, number) {
  const { kept, passed } = ratingOf(version)
  return rate(version, { kept: [...kept.filter(one => one !== number), number], passed: passed.map(group => group.filter(one => one !== number)).filter(group => group.length) })
}

export function unkeep(version, number) {
  const { best, kept, want } = ratingOf(version)
  return rate(version, { kept: kept.filter(one => one !== number), want: want.filter(one => one.number !== number), ...best === number && { best: 0 } })
}

/** Whoever wants a part of a draft again keeps the draft. */
export function wantPart(version, number, part) {
  const { kept, want } = ratingOf(version), others = want.filter(one => one.number !== number || one.part !== part)
  return rate(version, others.length < want.length ? { want: others } : { want: [...want, { number, part }], ...!kept.includes(number) && { kept: [...kept, number] } })
}

export const saidOf = (version, number) => ratingOf(version).said.filter(one => one.number === number)

/** `now` in place of `before`; without `before` a new sentence, without `now` one less. */
export function say(version, before, now) {
  const { said } = ratingOf(version)
  return rate(version, { said: before ? said.flatMap(one => one === before ? now ? [now] : [] : [one]) : [...said, now] })
}

/** What only an AI can bring into the next wall. */
export const hasWishes = version => { const { want, said } = ratingOf(version); return want.length + said.length > 0 }

/** The next wall of an AI begins from the pictures the person kept. */
export const forNextWall = (version, given) => ratingOf(version).kept.length ? { ...given, settings: { ...given.settings, like: 'rated' } } : given
