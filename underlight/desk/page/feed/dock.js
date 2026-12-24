import { h } from '../dom.js'
import { say, spoken } from '../server.js'
import { act } from '../sign.js'
import { desk } from '../state.js'
import { openEnvelope } from '../envelopes.js'
import { openers, openersKey } from '../menus/menus.js'
import { near } from '../asking/asking.js'
import { aiKey } from '../asking/shows.js'
import { imagine } from './asked.js'

/** The line under the words: a picture of one's own, the three menus, and the key. */
export const line = key => [
  h('div', { class: 'at-hand' }, act('image', say('feed.picture'), { class: 'lays', title: say('feed.picture'), 'aria-label': say('feed.picture'), onclick: () => openEnvelope('mine') }), ...openers()),
  aiKey(imagine, !desk.words.trim()),
  key
]
/** Who gives way when the line is too long for the slip, one after the other: the words at the settings, the word for the picture, the seconds, the name of the LoRA. The base model is the last. */
const GIVES = ['two', 'one', 'none', 'sign', 'seconds', 'close', 'short', 'ten', 'all'].map(one => `gives-${one}`)
export function fitLine() {
  const line = document.querySelector('.dock .at-hand')
  if (!line?.clientWidth) return
  const given = line.closest('.foot').classList
  given.remove(...GIVES)
  for (const one of GIVES) {
    if (line.scrollWidth <= line.clientWidth) return
    given.add(one)
  }
}
const sized = new ResizeObserver(() => fitLine())
sized.observe(document.getElementById('work'))
document.fonts?.ready.then(fitLine)

export const lineKey = () => [spoken(), openersKey(), desk.card.id, near(), !desk.words.trim()]
