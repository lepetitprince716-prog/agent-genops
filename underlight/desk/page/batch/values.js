import { desk } from '../state.js'
import { valueOf } from '../dials.js'
import { door } from '../rulers.js'

/** What the engine says of several pictures at once: how many, how far apart, how fine. Nothing for a card that knows none of it. */
export const batchOf = () => (desk.card && door.knobs()?.batch) ?? null
export const valueNow = name => valueOf(name) ?? batchOf()?.[name]?.now

const FEW = 4
export const isDraft = () => valueNow('quality') === 'draft'
export const qualityNow = () => batchOf()?.quality?.tried.find(({ id }) => id === valueNow('quality')) ?? null
/** Drafts come by the dozen; a number up to four belongs to the finer ones. */
export function countNow() {
  const count = valueNow('count')
  return isDraft() ? count > FEW ? count : qualityNow()?.count : count ?? 1
}
export const COUNTS = { draft: [12, 20, 32] }
