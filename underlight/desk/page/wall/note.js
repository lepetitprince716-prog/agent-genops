import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, isWall, top } from '../state.js'
import { copyLetter, wanted } from '../actions.js'
import { HERE } from '../english.js'
import { isHere, others } from '../guest.js'
import { forNextWall, hasWishes, ratingOf } from './rating.js'
import { word } from './place.js'

/** Nobody wrote these pictures one by one: that is said, with the way to better ones. */
function isOneSentence(version) {
  const said = version.pieces.map(piece => piece.facts.prompt ?? ''), shortest = said.reduce((one, other) => other.length < one.length ? other : one)
  return ['', HERE].includes(version.written_by) && !version.settings.begins && said.every(words => words.startsWith(shortest))
}

const toMyAi = (words, given) => h('div', { class: 'wall-note' }, h('p', { class: 'quiet' }, words), given && h('button', { type: 'button', class: 'key low', onclick: () => copyLetter(given()) }, say('desk.copy')))

/** What was marked and written waits for an AI: the one at the table reads it itself, any other gets it in the letter. */
export function wishNote() {
  const who = desk.guest.who || others().find(program => program.connected)?.name
  return isHere() ? toMyAi(word('to_ai.here', { who: who || say('desk.my_ai') })) : toMyAi(word('to_ai'), () => forNextWall(top(), wanted()))
}

/** One line under the words of a wall, as `[key, make]`. */
export function wallNote(version) {
  if (!isWall(version)) return null
  if (hasWishes(version)) return [['wishes', isHere(), ratingOf(version).kept.length > 0], wishNote]
  return isOneSentence(version) ? [['one'], () => toMyAi(word('same_words'), wanted)] : null
}
