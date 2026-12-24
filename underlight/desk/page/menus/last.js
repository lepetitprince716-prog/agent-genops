import { remember, remembered } from '../dom.js'
import { desk, model } from '../state.js'
import { valueOf } from '../dials.js'

const KEPT = 'underlight-model'
const now = () => JSON.stringify([desk.card.id, model(), valueOf('base') ?? ''])
let begun = '', last = null

/** What draws stays from one visit to the next: what the person chose last, or else what the newest picture was drawn with. `newest` is null as long as the feed has not come. */
export function keepModel(newest) {
  if (last !== null) {
    if (last !== now()) remember(KEPT, last = now())
    return
  }
  begun ||= now()
  // somebody was quicker
  if (begun !== now()) return void remember(KEPT, last = now())
  let kept = null
  try { kept = JSON.parse(remembered(KEPT)) } catch { /* as if nothing had been chosen */ }
  if (!kept && newest === null) return
  const [card, id, base] = kept ?? [newest?.card, newest?.choice, newest?.settings?.base ?? ''], choice = card === desk.card.id && desk.card.models.find(one => one.id === id)
  if (choice && !(choice.fetch && !choice.begun)) {
    desk.model = id === desk.card.model ? '' : id
    if (base) desk.touched = { ...desk.touched, base }
  }
  last = now()
}
