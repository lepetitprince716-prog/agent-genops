import { act } from '../actions.js'
import { desk, show } from '../state.js'
import { spoken } from '../server.js'
import { saidOf } from './rating.js'

/** What was said about the draft lies on the slip for the next change, to be pressed or written anew. */
export async function large(version, number) {
  const words = saidOf(version, number).map(one => one.words)
  desk.unsent = false
  const drawn = await act('pick_one', { sheet: desk.sheet.id, version: version.id, number })
  if (!drawn) return
  desk.next = words.join(/^(zh|ja)/.test(spoken()) ? '，' : ', ')
  show()
}
