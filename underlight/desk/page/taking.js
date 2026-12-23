import { desk, nameOf, onlyWords, show, top, view } from './state.js'
import { hold, newSheet } from './actions.js'
import { choosePicture } from './colours/drop.js'

export const takes = (card, what) => Object.values(card.takes).includes(what)

/** The marks of a drawing with nothing behind them lie beside it as a file of their own. Only then can colour go under them. */
export const isDrawing = version => version?.pieces.some(piece => piece.file.endsWith('.clear.png'))

export const linesCard = () => desk.cards.find(card => card.id === 'picture_to_lines')

/** What has to be done before this card can take the picture on the table. */
export const comesFirst = card => takes(card, 'areas') && top()?.picture && !isDrawing(top()) ? linesCard() : null

const TOOLS = { mark: 'slipOn', lamps: 'lampOn', poster: 'lettersOn', areas: 'coloursOn' }

export const held = () => desk.cards.find(card => card.id === desk.hand) ?? null

/** The name of the tool that lies on the picture, if one does. */
export function toolOn() {
  const version = top(), here = version?.picture && nameOf(desk.sheet.id, version.id) + version.picture
  return here ? [...Object.values(TOOLS), 'savingOn'].find(tool => desk[tool] === here) ?? '' : ''
}

export function putAway() {
  for (const tool of [...Object.values(TOOLS), 'savingOn']) desk[tool] = ''
}

export function take(id) {
  const card = desk.cards.find(card => card.id === id)
  if (!card) return
  Object.assign(desk, { open: '', hand: '', turning: false, connecting: false, trouble: null })
  putAway()
  if (takes(card, 'file')) return choosePicture()
  if (onlyWords(card)) {
    newSheet(card)
    return void queueMicrotask(() => document.getElementById('words')?.focus())
  }
  if (!top()?.picture || top().state !== 'done') return lie(id)
  lay(card)
}

function lie(id) {
  desk.hand = id
  show()
}

function lay(card) {
  const tool = Object.entries(TOOLS).find(([what]) => takes(card, what))?.[1]
  if (!tool || comesFirst(card)) return lie(card.id)
  desk.hand = ''
  return hold(tool, nameOf(desk.sheet.id, top().id) + top().picture)
}

export const save = () => hold('savingOn', nameOf(desk.sheet.id, top().id) + top().picture)

/** A card that waits for its picture, or for the step before it, goes on by itself when that is there. */
let waited = ''
view(() => {
  const card = held(), version = top()
  const ready = Boolean(card && version?.picture && version.state === 'done' && !comesFirst(card))
  if (card && !ready) waited = card.id
  else if (ready && waited === card.id) { waited = ''; queueMicrotask(() => lay(card)) }
  else if (!card) waited = ''
})
