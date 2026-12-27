import { HERE } from '../english.js'
import { onlyWords } from '../state.js'

const DIALS = ['count', 'variety', 'quality'], SIDES = ['width', 'height']
const shapesOf = (card, choice) => card?.settings.find(({ id, stands_for, only_for }) => id === 'shape' && stands_for && (only_for ?? [choice]).includes(choice))?.stands_for ?? {}

/** What goes back onto the slip from a press: its sentence, its model and every value it was drawn with that is not simply the tested one of the model. */
export function reused(its, cards) {
  const own = cards.find(({ id }) => id === its.card), drafts = own?.gives === 'drafts', card = drafts ? cards.find(onlyWords) : own
  // a value left out here would be filled with the one used last, so these are said even when they are the usual ones
  const batch = Object.fromEntries(DIALS.filter(name => name in its.batch).map(name => [name, its.batch[name]]))
  return { card, model: its.choice === card?.model ? '' : its.choice, touched: drafts ? { ...ofDrafts(its, own, card), ...batch, quality: 'draft', count: its.pieces.length } : { ...its.by_hand, ...batch }, like: wrote(its, drafts) }
}

/** Drafts are smaller, so their shape goes along instead of their size. */
function ofDrafts(its, own, card) {
  const { count, ...by_hand } = its.by_hand, small = shapesOf(own, its.choice)
  const shape = Object.keys(small).find(name => SIDES.every(side => small[name][side] === its.settings[side]))
  for (const side of SIDES) delete by_hand[side]
  return { ...by_hand, ...shapesOf(card, its.choice)[shape] }
}

function wrote(its, drafts) {
  if (!its.prompt || !its.written_by || its.written_by === HERE) return null
  return { name: `${its.sheet}/${its.version}`, words: its.idea, prompt: drafts ? its.prompt.split('\n')[0] : its.prompt, who: its.written_by, choice: its.choice }
}
