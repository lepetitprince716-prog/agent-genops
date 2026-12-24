import { say } from '../server.js'
import { act } from '../sign.js'
import { sendOrKeep, wanted } from '../actions.js'
import { desk, model } from '../state.js'
import { sent } from '../at_feed.js'
import { valueOf } from '../dials.js'
import { batchOf, countNow } from '../batch/values.js'
import { askAi, outOf, withdraw } from '../asking/asking.js'

const FOUR = 4
/** What stands on the slip goes to the person's AI: it writes the words, and the pictures come. */
export async function imagine() {
  const { idea, card, model: chosen, settings } = wanted()
  if (!idea) return
  desk.looksUp?.(idea)
  const ask = await askAi('imagine', { idea, card, model: chosen, settings })
  if (!ask) return
  sent(idea)
}
export const rewrite = its => ({ idea: its.idea || its.title, sheet: its.sheet, card: its.card, model: its.choice, settings: its.by_hand })

/** As soon as the words are on the sheet the press itself lies there. */
export const isOnItsWay = ask => !desk.heard[ask.sheet]?.versions.some(({ made_at, card }) => card && made_at >= ask.made_at)

/** The places of the pictures that will come, in the shape of a press. */
export function asPress(ask) {
  const { given = {} } = outOf(ask), settings = { width: valueOf('width'), height: valueOf('height'), ...given.settings }, count = Math.min(settings.count ?? (batchOf() ? countNow() : FOUR), FOUR)
  return {
    asked: ask, sheet: ask.sheet || ask.id, version: 'asked', title: '', card: given.card ?? desk.card.id, choice: given.model || model(), idea: ask.idea, prompt: '', written_by: '', state: 'asked', picture: '', width: settings.width, height: settings.height,
    made_at: ask.made_at, settings, batch: {}, by_hand: {}, liked: [], pieces: Array.from({ length: count }, () => ({ file: '', kind: 'picture', facts: {}, width: settings.width, height: settings.height }))
  }
}

/** Nobody has to wait for an AI: the same sentence can be drawn as it is. */
export const asTheySaid = ask => act('again', say('feed.as_said'), { onclick: async () => {
  const { given = {} } = outOf(ask)
  await withdraw(ask)
  await sendOrKeep('draw', { card: desk.card.id, ...given, idea: ask.idea, sheet: ask.here ? '' : ask.sheet })
} })
