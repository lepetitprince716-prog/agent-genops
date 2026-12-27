import { h } from './dom.js'
import { say, size } from './server.js'
import { desk } from './state.js'
import { sendOrKeep } from './actions.js'
import { take } from './taking.js'
import { act } from './sign.js'
import { noted } from './english.js'

/** A sign whose letters this model only makes strokes of: another model writes them, or the card that sets real type over the picture. */
export function letters(version) {
  const { letters: signs, instead } = noted(version)
  if (!signs) return []
  const draws = instead && say(instead.bytes ? 'words.fetch_and_draw' : 'words.draw_with', { model: instead.name, size: size(instead.bytes ?? 0) })
  return h('div', { class: 'beneath' }, h('span', { class: 'quiet' }, say('words.letters', { letters: signs.join(say('words.between')) })),
    draws && act('pen', draws, { onclick: () => sendOrKeep('draw', { idea: version.idea, card: version.card, model: instead.model, sheet: desk.sheet.id, settings: {} }, true) }),
    desk.lettering && act('image', desk.cards.find(card => card.id === desk.lettering).name, { onclick: () => take(desk.lettering) }))
}
