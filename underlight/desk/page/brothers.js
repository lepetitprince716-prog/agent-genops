import { desk, filmOf, isLettered, nameOf, onlyWords, top } from './state.js'

const APART = ['seed', 'variety', 'prompt', 'unfinished']
export const picturesOf = version => version?.pieces?.filter(piece => piece.kind === 'picture') ?? []
/** It was drawn, and nobody put it away or deleted it since. */
export const lies = piece => Boolean(piece?.file) && !piece.away

/** One press of a card that draws from words: its pictures are brothers. Five values of one setting are something else, they hang on a strip. */
export function isBatch(version) {
  const card = desk.cards.find(card => card.id === version?.card)
  if (!card || card.own || card.page || card.gives !== 'picture' || !onlyWords(card) || isLettered(version) || filmOf(version)) return false
  const lying = picturesOf(version)
  return lying.length < 2 || lying.every(({ facts }) => Object.entries(facts).every(([name, fact]) => APART.includes(name) || typeof fact === 'object'))
}

let at = { version: '', number: 0 }
const here = version => version && nameOf(desk.sheet.id, version.id)

/** Which picture of a batch lies there large, from 1, or 0 for all of them. */
export const openedIn = version => isBatch(version) && at.version === here(version) && picturesOf(version)[at.number - 1]?.file ? at.number : 0
export const lay = number => { at = { version: here(top()), number } }
export const layAt = (version, number) => { at = { version, number } }

/** The address of each picture as it was last seen small. Its large one lies on it until it has come itself. */
const seen = new Map()
export const wasSeen = (version, number, address) => seen.set(`${version} ${number}`, address)
export const seenAs = (version, number) => seen.get(`${version} ${number}`) ?? ''

/** The words this very picture was drawn from. */
export const promptOf = (version, number) => picturesOf(version)[number - 1]?.facts.prompt || version.prompt

const plain = words => words.trim().toLowerCase().replace(/[\s.。]+$/, '')
/** The model read other words than the person's sentence, whoever wrote them. */
export const readOther = ({ prompt, idea, wrote }) => Boolean(prompt) && !wrote && (!idea || !plain(prompt).includes(plain(idea)))
