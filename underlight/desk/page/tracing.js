import { ask } from './server.js'
import { desk, nameOf, show } from './state.js'
import { linesCard } from './taking.js'

const looksLike = {}
let offered = {}

/** Which of a card's ways lies ready for this picture. One that somebody pressed stays; before that a picture may say itself whether it is drawn or a photo. */
export function wayFor(card, kinds, version) {
  const name = nameOf(desk.sheet.id, version.id)
  if (offered.name !== name && desk.kind === offered.way) desk.kind = ''
  if (kinds.some(({ id }) => id === desk.kind)) return desk.kind
  if (card === linesCard() && !(name in looksLike)) learn(name, version)
  pressed = ''
  offered = { name, way: kinds.length > 1 ? looksLike[name] || kinds[0].id : '' }
  return offered.way
}

let pressed = ''
/** The way somebody pressed, not the one that lay ready. */
export const chosenWay = () => pressed === desk.kind ? pressed : ''

export function chooseWay(way) {
  offered = {}
  pressed = way
  desk.kind = way
  show()
}

async function learn(name, version) {
  looksLike[name] = ''
  const answer = await ask('way_to_lines', { sheet: desk.sheet.id, version: version.id })
  looksLike[name] = answer.ok ? answer.result.model : ''
  if (offered.name === name && desk.kind === offered.way) desk.kind = ''
  show()
}
