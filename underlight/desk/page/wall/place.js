import { desk, nameOf, pictureAt, show } from '../state.js'
import { say } from '../server.js'
import { rate, ratingOf } from './rating.js'
import { broughtBack } from './rounds.js'

/** Where somebody is with a wall: at the whole of it (''), at four (`four`) or at what stayed (`end`), and the way back from there. It outlasts the page. */
const KEY = 'underlight-picking'
let at = { wall: '', mode: '', steps: [] }
try { at = { ...at, ...JSON.parse(localStorage.getItem(KEY)) } } catch {}

const nameOfWall = version => nameOf(desk.sheet.id, version.id)
const isHere = version => at.wall === nameOfWall(version)
function keep(changed) {
  at = { ...at, ...changed }
  try { localStorage.setItem(KEY, JSON.stringify(at)) } catch {}
}

export const word = (key, facts) => say(`card.draft_wall.${key}`, facts)
export const isGoing = version => ['waiting', 'drawing'].includes(version.state)
export const draftAt = (version, number, width) => `${pictureAt(nameOfWall(version), version.pieces[number - 1].file, width)}&number=${number}`

export function modeOf(version) {
  if (!isHere(version) || desk.open || desk.turning || desk.hand) return ''
  return at.mode === 'end' && !ratingOf(version).kept.length ? '' : at.mode
}

export function go(version, mode) {
  keep({ wall: nameOfWall(version), mode, steps: isHere(version) ? at.steps : [] })
  Object.assign(desk, { open: '', turning: false, connecting: false, letterOut: false })
  show()
}

/** Changes what is decided so that it can be taken back. */
export function decide(version, given) {
  const { best, kept, passed, want } = ratingOf(version)
  keep({ steps: [...at.steps, { mode: at.mode, rating: { best, kept, passed, ...given.want && { want } } }] })
  return rate(version, given)
}

export const canStepBack = version => isHere(version) && at.steps.length > 0

/** What was written meanwhile stays, and so does a draft somebody wants a part of. */
export function stepBack(version) {
  const { mode, rating } = at.steps.at(-1), wanted = (rating.want ?? ratingOf(version).want).map(({ number }) => number)
  keep({ mode, steps: at.steps.slice(0, -1) })
  return rate(version, { ...rating, kept: [...new Set([...rating.kept, ...wanted])] })
}

export function startOver(version) {
  go(version, 'four')
  return decide(version, { best: 0, kept: [], passed: [], want: [] })
}

export const bringBack = (version, number) => decide(version, broughtBack(ratingOf(version), number))

/** The wall as `rounds.js` counts it. */
export const wallNow = version => ({
  drafts: version.pieces.map((piece, place) => ({ number: place + 1, file: piece.file, ...piece.facts })).filter(piece => piece.file),
  rating: ratingOf(version), coming: isGoing(version) ? version.pieces.filter(piece => !piece.file).length : 0
})
