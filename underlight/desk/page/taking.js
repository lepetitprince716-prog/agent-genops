import { desk, drawnFromWords, filmOf, isLettered, isWall, nameOf, onlyWords, show, top, view } from './state.js'
import { newSheet } from './actions.js'
import { alone } from './alone.js'
import { openedIn, picturesOf } from './brothers.js'
import { best } from './wish.js'
import { choosePicture } from './colours/drop.js'
import { setUp, stagedOn, unfinished } from './stage/mount.js'
import { inUse, putAway, toolOn, TOOLS } from './hand.js'
import { afterTurned } from './live.js'
import { begun } from './begun.js'

export const takes = (card, what) => Object.values(card.takes).includes(what)

/** The marks of a drawing with nothing behind them lie beside it as a file of their own. Only then can colour go under them. */
export const isDrawing = version => version?.pieces.some(piece => piece.file.endsWith('.clear.png'))

/** Whether somebody writes for this card. */
export const writes = card => card.models.some(model => model.writing)

const isSolid = version => version.pieces.some(piece => piece.kind === 'model')

export const linesCard = () => desk.cards.find(card => card.id === 'picture_to_lines')

/** What has to be done before this card can take what lies on the table. A picture alone is no help to a card that needs a figure. */
export const comesFirst = card => {
  const version = top()?.picture ? top() : null
  if (takes(card, 'solid')) return version && isSolid(version) ? null : desk.cards.find(other => other.gives === 'model' && takes(other, 'picture')) ?? null
  return version && takes(card, 'areas') && !isDrawing(version) ? linesCard() : null
}

const toolOf = card => card.opens === 'save_as' ? 'savingOn' : Object.entries(TOOLS).find(([what]) => takes(card, what))?.[1]

/** Colours and lamps have their rulers on the picture. That tool opens for what an AI turned there, and takes it in as long as the person has begun nothing with it. */
afterTurned(told => {
  const version = top(), tool = told.sheet === desk.sheet?.id && version?.id === told.version && ['gradeOn', 'lampOn'].find(tool => cardOf(tool)?.id === version.card)
  if (!tool || !Object.values(told.turned).some(({ by }) => by !== 'person')) return
  if (!toolOn()) return inUse() || take(version.card)
  if (toolOn() !== tool || begun(tool, nameOf(desk.sheet.id, version.id)).had) return
  desk.retold++
  show()
})

/** Whether the picture on the table can have this card's tool on it now. */
export const canLie = card => Boolean(toolOf(card)) && !comesFirst(card) && !waitsForModel(card)

/** Some leave the picture where it is and lie beside it with what one chooses. */
export const liesBeside = tool => ['slipOn', 'partsOn', 'largerOn', 'paperOn', 'gradeOn', 'movesOn', 'rowOn', 'apartOn', 'keepsOn'].includes(tool)

/** The card a tool belongs to: the one that was taken, where several open the same tool. */
export const cardOf = tool => desk.cards.find(card => card.id === desk.entry && tool === toolOf(card)) ?? desk.cards.find(card => Object.entries(TOOLS).some(([what, its]) => its === tool && takes(card, what)))

/** What stands over a tool. The cards may come after it, where a page was loaded anew. */
export const nameOfTool = tool => cardOf(tool)?.name ?? ''

export const held = () => desk.cards.find(card => card.id === desk.hand) ?? null

/** A tool that lay on a picture when the page was loaded anew lies there again, with what was begun. */
const HELD = 'underlight-hand'
view(() => {
  if (!desk.opened) return
  const tool = toolOn(), stage = stagedOn()
  try { tool ? sessionStorage.setItem(HELD, JSON.stringify({ tool, entry: desk.entry, sheet: desk.sheet.id, version: top().id })) : stage ? sessionStorage.setItem(HELD, JSON.stringify({ stage })) : sessionStorage.removeItem(HELD) } catch { /* the tool is taken by hand then */ }
})
export function takeAgain(sheet) {
  let held = null
  try { held = JSON.parse(sessionStorage.getItem(HELD)) } catch { /* as if there had been none */ }
  if (held?.stage && held.stage === sheet?.id) return setUp(held.stage)
  const version = held?.sheet === sheet?.id && sheet?.versions.find(({ id, state }) => id === held.version && state === 'done')
  if (version) Object.assign(desk, { sheet: { ...sheet, now: version.id }, entry: held.entry, [held.tool]: nameOf(sheet.id, version.id) + version.picture })
}

let byKeys = false
addEventListener('keydown', () => { byKeys = true }, true)
addEventListener('pointerdown', () => { byKeys = false }, true)

/** `tool` names the field that holds which picture it lies on. The keyboard goes along: onto the tool, and back to the head of the picture. */
export async function hold(tool, on) {
  desk[tool] = on
  if (!on) desk.entry = ''
  show()
  await null
  const place = on ? document.querySelector('#stage .on-top > *')?.shadowRoot?.querySelector('[tabindex]') : byKeys && document.querySelector('.picture .act')
  if (place) place.focus({ preventScroll: true })
}

/** What was written for a card in the hand waits with it. What lay on the desk before comes back there. */
let lay_there = ''
const wordsOf = id => begun(`words ${id}`, top() ? nameOf(desk.sheet.id, top().id) : '')
export function putDown() {
  if (!desk.hand) return
  wordsOf(desk.hand).keep(desk.next.trim() ? desk.next : null)
  Object.assign(desk, { next: lay_there, hand: '', kind: '' })
  lay_there = ''
}

export function take(id) {
  const card = desk.cards.find(card => card.id === id)
  if (!card) return
  putDown()
  Object.assign(desk, { open: '', hand: '', stage: null, turning: false, connecting: false, trouble: null })
  putAway()
  if (takes(card, 'file') && !card.own) return choosePicture()
  if (takes(card, 'stage')) return setUp(unfinished(card), '', null, card.begins ? card : null)
  if (onlyWords(card)) {
    // The empty sheet is for something new. Every other card for words begins with those of the picture that lies here.
    const lies = card !== desk.cards.find(onlyWords) && drawnFromWords(top())
    return lies ? newSheet(card, lies.idea, lies.width === lies.height ? 'square' : lies.width > lies.height ? 'wide' : 'tall') : newSheet(card)
  }
  if (!top()?.picture || top().state !== 'done' || isWall(top())) return lie(id)
  // of four, the one that is looked at
  const number = picturesOf(top()).length > 1 && openedIn(top())
  if (number) return void alone(top(), number).then(there => there && picturesOf(top()).length < 2 && take(id))
  lay(card)
}

/** The card that goes on with a picture that is being made: it is taken by itself once the picture is there, unless somebody has gone on with something else. */
let follows = null
/** `ready(version)` is called just before. Without an `id` the picture is saved. */
export const takeWhenDone = (id, { sheet, version }, ready = () => {}) => { follows = { id, name: nameOf(sheet, version), ready } }
/** The letters of a poster are set anew on its larger picture, as a version of their own. That one is waited for too. */
const lettersFollow = version => !isLettered(version) && desk.sheet.versions.some(other => other.id === version.settings.picture && isLettered(other))
view(() => {
  const version = top()
  if (!follows) return
  if (version && isLettered(version) && nameOf(desk.sheet.id, version.source) === follows.name) follows.name = nameOf(desk.sheet.id, version.id)
  const { id, name, ready } = follows, its = Boolean(version) && nameOf(desk.sheet.id, version.id) === name
  if (its && ['waiting', 'drawing'].includes(version.state) || its && version.state === 'done' && !version.trouble && lettersFollow(version)) return
  follows = null
  if (its && version.state === 'done' && !lettersFollow(version) && !toolOn() && !desk.hand && !desk.next.trim()) queueMicrotask(() => { ready(version); id ? take(id) : save() })
})

/** Takes the card that was offered for these words, and brings them along wherever they are still of use. */
export function accept(card, words) {
  putDown()
  if (onlyWords(card)) return void newSheet(card, words)
  const later = takes(card, 'file') && !card.own && best(words, desk.cards.filter(other => other !== card))
  desk.next = later || writes(card) && (card.own || !takes(card, 'file')) ? words : ''
  take(card.id)
}

function lie(id) {
  desk.hand = id
  lay_there = desk.next
  if (writes(desk.cards.find(card => card.id === id)) && !desk.next.trim()) desk.next = wordsOf(id).had ?? ''
  show()
}

/** The tool of a card that finds something in the picture itself cannot lie there before its model does. */
export const waitsForModel = card => ['lamps', 'places', 'things'].some(what => takes(card, what)) && Boolean(card.models.find(model => model.id === card.model)?.lacks)

function lay(card) {
  const tool = toolOf(card)
  if (!canLie(card)) return lie(card.id)
  desk.hand = ''
  desk.entry = card.begins ? card.id : ''
  return hold(tool, nameOf(desk.sheet.id, top().id) + top().picture)
}

export const save = () => { Object.assign(desk, { entry: '', open: '' }); return hold(filmOf(top()) ? 'keepsOn' : 'savingOn', nameOf(desk.sheet.id, top().id) + top().picture) }

/** A card that waits for its picture, or for the step before it, goes on by itself when that is there. */
let waited = ''
view(() => {
  const card = held(), version = top()
  const ready = Boolean(card && version?.picture && version.state === 'done' && !isWall(version) && !comesFirst(card) && !waitsForModel(card))
  if (card && !ready) waited = card.id
  else if (ready && waited === card.id) { waited = ''; queueMicrotask(() => lay(card)) }
  else if (!card) waited = ''
})
