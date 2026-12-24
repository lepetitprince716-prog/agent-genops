import { desk, isBare } from './state.js'
import { toolOn } from './hand.js'
import { isBatch, openedIn, picturesOf } from './brothers.js'

/** The feed lies there while no sheet does: every press that was ever drawn, and over it the slip to write on. */
export const atFeed = () => desk.opened && !desk.firstStart && !desk.sheet && !desk.bringing && !desk.stage && !desk.turning && !desk.connecting && !desk.hand && !toolOn()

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

/** The slip is free for the next sentence; what was set stays, as it does with every press. */
let last = ''
/** The sentence of this visit that went out last, or else `newest`. */
export const lastSaid = (newest = '') => last || newest
export function sent(idea) {
  last = idea || last
  Object.assign(desk, { words: '', prompt: null, unsent: Boolean(desk.model || Object.keys(desk.touched).length) })
}
