import { act, lift, putOnTop, sendOrKeep } from '../actions.js'
import { desk, wordsFor } from '../state.js'
import { take, takes } from '../taking.js'
import { picturesOf } from '../brothers.js'
import { valueNow } from './values.js'

const several = version => picturesOf(version).length > 1
/** A press in the feed lies on a sheet that need not lie on the table, and one that waited for a file still means the pictures it was made under. */
const placeOf = version => version.sheet ? `${version.sheet}/${version.version}` : `${desk.sheet.id}/${version.id}`
const asDrawn = version => ({ idea: version.idea, card: version.card, sheet: placeOf(version) })
const MOST = 4
/** How many come is what stands in the row, also when that was turned after this one was drawn. Without a number the pack would draw this one alone. */
const asMany = () => ({ count: Math.min(valueNow('count') ?? MOST, MOST) })

/** New ones that begin from this picture: `slight`, `strong`, or `new` for the same words seen anew. */
export const vary = (version, number, how) => sendOrKeep('draw', { ...asDrawn(version), number, ...how === 'new' ? { once_more: true, settings: asMany() } : { settings: { vary: how, ...asMany() } } })

/** The same words and the same marks once more, with another seed. Without a seed it would be the same picture. */
export const again = version => version.settings.seed === undefined ? null : () => sendOrKeep('draw', { ...asDrawn(version), once_more: true })

export const larger = () => desk.cards.find(card => takes(card, 'larger')) ?? null
export const enlarge = (version, number) => { const card = larger(); return sendOrKeep('draw', { idea: version.sheet ? version.idea : wordsFor(card, version), card: card.id, sheet: placeOf(version), settings: {}, ...several(version) && { number } }) }
export const finish = (version, number) => sendOrKeep('draw', { ...asDrawn(version), number, settings: { quality: 'hd' } })

/** What is written under one picture changes that one. */
export const change = (version, number, card, words) => sendOrKeep('draw', { idea: words, card: card.id, sheet: placeOf(version), settings: {}, ...several(version) && { number } })

/** A tool lies on a version. One picture out of several becomes one first, once. */
export async function onto(version, number, id) {
  if (several(version)) {
    const { file } = picturesOf(version)[number - 1], lies = desk.sheet.versions.find(other => other.source === version.id && other.picture === file && other.state === 'done')
    if (lies) await putOnTop(lies.id)
    else if (await act('pick_one', { sheet: desk.sheet.id, version: version.id, number })) await lift(desk.sheet.id, { stay: true })
    else return
  }
  take(id)
}
