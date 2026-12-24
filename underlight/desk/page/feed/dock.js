import { say, spoken } from '../server.js'
import { act } from '../sign.js'
import { desk } from '../state.js'
import { openEnvelope } from '../envelopes.js'
import { openers, openersKey } from '../menus/menus.js'

/** The line under the words: a picture of one's own, the three menus, and the key. */
export const line = key => [
  act('image', say('feed.picture'), { class: 'lays', title: say('feed.picture'), onclick: () => openEnvelope('mine') }),
  ...openers(),
  key
]
export const lineKey = () => [spoken(), openersKey(), desk.card.id]
