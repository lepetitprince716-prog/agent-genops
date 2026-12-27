import { desk, isBare } from './state.js'
import { toolOn } from './hand.js'
import { isBatch, openedIn, picturesOf } from './brothers.js'

/** The feed lies there while no sheet does: every press that was ever drawn, and over it the slip to write on. */
export const atFeed = () => desk.opened && !desk.firstStart && !desk.sheet && !desk.bringing && !desk.stage && !desk.turning && !desk.connecting && !desk.hand && !toolOn()

/** What begins now is seen there without being told of: nothing lies over the feed, and its newest row is in view. */
export const seesNewest = () => atFeed() && !desk.open && !document.querySelector('dialog[open], .drawers') && (desk.atNewest?.() ?? true)

/** Several pictures of one press are looked at in the feed, until one of them is opened. */
export const belongsToFeed = version => isBatch(version) && picturesOf(version).length > 1 && !openedIn(version)

/** What needs the table as soon as it is there, whoever began it. */
export const wantsTable = version => version?.state === 'yours' || isBare(version)

/** What stood on the slip while a picture was looked at. */
let slip = null
export function setsOut() { slip = { words: desk.words, touched: desk.touched, model: desk.model, card: desk.card } }
export function comesHome() {
  if (!slip) return
  Object.assign(desk, slip, { unsent: Boolean(slip.words || slip.model || Object.keys(slip.touched).length) })
  slip = null
}

/** The words an AI wrote for a sentence, taken from an earlier press: `{ name, words, prompt, who, choice }`. They hold as long as the sentence is the same and the model is written to in the same way. */
export function likeNow() {
  const its = desk.like, writing = id => desk.card?.models.find(one => one.id === (id || desk.card.model))?.writing
  return its && !desk.sheet && desk.words.trim() === its.words.trim() && writing(desk.model) === writing(its.choice) ? its : null
}

/** The sentence stays, marked, so that the next one takes its place and a small change needs no writing again. What was set stays too. */
let last = ''
/** The sentence of this visit that went out last, or else `newest`. */
export const lastSaid = (newest = '') => last || newest
export const isSaid = () => Boolean(last) && desk.words.trim() === last
export function sent(idea) {
  last = idea || last
  Object.assign(desk, { prompt: null, marks: true, unsent: Boolean(desk.model || Object.keys(desk.touched).length || desk.words.trim() && !isSaid()) })
}
