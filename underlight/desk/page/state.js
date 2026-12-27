import { joined } from './held.js'

/** What the server last said, and the words and settings the person has not sent yet.
 * @type {{ sheet: Served.Sheet | null, trouble: Served.Trouble | null, [name: string]: any }} */
export const desk = {
  opened: false, closed: false, busy: false, language: '', depth: 'first', firstStart: false,
  cards: [], models: [], base: undefined, card: null, sheets: [], sheet: null, heard: {}, progress: {}, tasks: {}, waiting: null, questions: [], answered: '', trouble: null, offers: new Set(),
  circle: '', slipOn: '', light: '', lampOn: '', lettering: '', lettersOn: '', partsOn: '', largerOn: '', paperOn: '', gradeOn: '', movesOn: '', rowOn: '', apartOn: '', keepsOn: '', savingOn: '', letterFor: null, speaks: null, words: '', like: null, marks: false, next: '', under: '', reads: false, open: '', hand: '', entry: '', turning: false, connecting: false, menu: '', writing: false, carried: '', shape: '', refused: '', offered: null, prompt: null, bringing: null, guest: { who: '', doing: null }, touched: {}, model: '', known: { under: [], held: {} }, letGo: null, unsent: false, letterOut: false, stage: null, stays: '', wentOn: '', looksAt: '', retold: 0, came: [], mine: ''
}

const views = []
let due = false

export const view = draw => views.push(draw)


export function show() {
  if (due) return
  due = true
  queueMicrotask(() => {
    due = false
    // one part that breaks leaves the others standing
    for (const draw of views) try { draw(desk) } catch (error) { setTimeout(() => { throw error }) }
  })
}

/** Tells the person why there was no answer. */
export function refused({ closed, trouble }) {
  if (closed) desk.closed = true
  else desk.trouble = trouble
  show()
}

/** A card that needs nothing but words begins a sheet. Every other one goes on with a picture. A file for a card of one's own is chosen on the card. */
export const onlyWords = card => Object.values(card.takes).every(what => what === 'words' || what === 'file' && card.own)
/** Whether a card has what it needs: a picture, unless words are enough or it brings one. */
export const canServe = (card, version) => Boolean(version?.picture || card.id === 'own' || onlyWords(card))

/** Nothing, while a picture of one's own is on its way: that one lies on the table then. */
export const top = () => desk.bringing ? null : desk.sheet?.versions.find(version => version.id === desk.sheet.now) ?? null

/** What was drawn from words alone. A changed place keeps the words of the picture it was changed on. */
export function drawnFromWords(version) {
  while (version && !desk.cards.some(card => card.id === version.card && onlyWords(card))) version = desk.sheet.versions.find(other => other.id === version.source)
  return version ?? null
}

/** What a card that needs no words of its own is sent with. Drawn once more it keeps the sentence of what it made; on another picture it takes the one that picture was drawn from. */
export const wordsFor = (card, version = top()) => version?.card === card.id && version.idea || drawnFromWords(version)?.idea || desk.sheet?.title

/** The picture a version goes on from, or the last one below it. */
export function pictureUnder(version) {
  const { versions } = desk.sheet
  return [version.before, version.source].map(id => versions.find(other => other.id === id && other !== version && other.picture)).find(Boolean) ?? versions.slice(0, versions.indexOf(version)).reverse().find(other => other.picture && other.state === 'done')
}

/** Whether a version is on its way. With ComfyUI gone nothing is, whatever the sheet said last. */
export const isGoing = version => !desk.closed && ['waiting', 'drawing'].includes(version?.state)
/** Whether this version was to become a picture and did not. */
export const isBroken = version => ['failed', 'stopped'].includes(version?.state)
/** The one button already draws a broken picture again, so the message on it does not offer the same a second time. */
export const leftToSay = (version, trouble) => desk.cards.some(({ id }) => id === version.card) ? { ...trouble, repairs: trouble.repairs.filter(repair => repair.do !== 'draw_again') } : trouble

/** The same once more would fill the graphics card once more, so where something smaller is offered that goes first. */
export const mayRepeat = version => isBroken(version) && desk.cards.some(({ id }) => id === version.card) && !(version.trouble?.code.startsWith('card_full_') && version.trouble.repairs.length)

/** A grey picture is a stage. */
export const isBare = version => Boolean(version?.settings?.stage) && !version.card
/** Whether this version is a wall of drafts, with nobody chosen yet. */
export const isWall = version => version?.pieces?.length > 1 && desk.cards.find(card => card.id === version.card)?.gives === 'drafts'

/** What was turned on a version since it was drawn, by whom and why. */
export const turnedSince = version => version?.turned ?? {}

/** The model that would draw now: the person's own choice, the one an AI turned to, the one of the version on top, or the one that suits this computer. */
export const model = () => desk.model || (drawnFromWords(top())?.card === desk.card.id && turnedSince(drawnFromWords(top())).model?.to) || (drawnFromWords(top())?.card === desk.card.id ? drawnFromWords(top()).choice : desk.card.model)

/** The film a version holds, and the card that made it: what is said under a clip makes another one. */
export const filmOf = version => version?.pieces?.find(piece => piece.kind === 'clip' && piece.file)
export const mover = version => filmOf(version) && desk.cards.find(card => card.id === version.card && card.gives === 'clip' && !onlyWords(card))

/** Real type lies on it. Where the card for that is not here its name is empty, and so is the card of a picture somebody brought. */
export const isLettered = version => Boolean(desk.lettering) && version.card === desk.lettering

/** Whether words under this picture lead anywhere: it is drawn anew from them, or the cards that change a picture lie here. */
export const hears = version => Boolean(drawnFromWords(version) || mover(version) || desk.cards.some(card => card.envelope === 'change'))

export const nameOf = (sheet, version) => `${sheet}/${version}`

/** The file is part of the address because a version that is drawn again keeps its name. */
export const pictureAt = (name, file, width) => `/underlight/picture/${name}?${new URLSearchParams({ ...(width && { width }), file })}`

/** A version from before the dials has words for what are numbers now. A number beside a word is what counts. */
function spelled(values, version) {
  const card = desk.cards.find(({ id }) => id === version.card), once = card?.models?.find(({ id }) => id === version.choice)?.once
  const said = Object.entries(values).map(([name, value]) => [card?.settings.find(setting => setting.id === name && (setting.only_for ?? [version.choice]).includes(version.choice))?.stands_for?.[value] ?? once?.[name]?.[value], { [name]: value }])
  return Object.assign({}, ...said.map(([means]) => means), ...said.map(([means, itself]) => means ? {} : itself))
}

/** What a version was drawn with, by the names of today. */
export const drewWith = version => version ? spelled(version.settings, version) : {}

/** What the next version of this card starts with when nobody touches anything: what the one on the table was drawn with, and what was turned on it since. */
export const standsOn = (version, card) => version?.card === card ? { ...version.settings, ...Object.fromEntries(Object.entries(turnedSince(version)).map(([name, { to }]) => [name, to])) } : {}

/** What this page's own hand has just set and nobody confirmed yet: `[name, value]`. */
let hand = () => []
export const listenToHand = act => { hand = act }

/** Take over the words and settings of the version on top, with what was turned since by whoever. What the person set here and the sheet has not taken yet stays. */
export function followTop() {
  const version = drawnFromWords(top()), its = desk.known.sheet === desk.sheet?.id
  if (desk.unsent && (!version || version.card !== desk.card.id || !its)) return
  if (!desk.unsent && desk.known.on !== version?.id) Object.assign(desk, { letGo: null })
  if (!version && desk.waiting && !desk.waiting.given.sheet) {
    const { idea: words, settings: touched, model, card } = desk.waiting.given
    return void Object.assign(desk, { words, touched, model, card: desk.cards.find(known => known.id === card) ?? desk.card })
  }
  desk.card = desk.cards.find(card => card.id === version?.card) ?? desk.card
  const now = held(version), under = Object.fromEntries(hand().map(([name, value]) => [name === 'idea' ? 'words' : name, value]))
  let mine = now.held
  if (desk.unsent) {
    mine = { ...desk.touched, model: desk.model || undefined, words: desk.words }
    for (const name of desk.known.under ?? []) mine[name] = desk.known.held[name]
    mine = joined(mine, desk.known.held, now.held)
  }
  const { model = '', words = '', prompt, ...touched } = { ...mine, ...under }
  desk.known = { ...now, under: Object.keys(under) }
  // also when the person set something after the picture that they picked was drawn
  desk.unsent = Object.keys(version?.given_back ?? {}).some(name => version.touched.includes(name)) || Object.keys(turnedSince(version)).length > 0 || desk.known.under.length > 0 || Object.keys({ ...mine, ...now.held }).some(name => JSON.stringify(mine[name]) !== JSON.stringify(now.held[name]))
  Object.assign(desk, { touched, model, words, prompt: prompt ?? (turnedSince(version).prompt?.held ? turnedSince(version).prompt.to : null) })
  if (version || !desk.carried) return
  const shape = desk.card.settings.find(({ id, only_for }) => id === 'shape' && (!only_for || only_for.includes(desk.model || desk.card.model)))
  Object.assign(desk, { words: desk.carried, carried: '', touched: { ...touched, ...shape?.stands_for?.[desk.shape] }, shape: '', unsent: true })
}

/** What the person holds on a version, drawn or only turned, and its words. */
function held(version) {
  const turned = turnedSince(version), its = Object.fromEntries(Object.entries({ ...version?.settings, ...version?.given_back }).filter(([name]) => version.touched.includes(name)))
  const touched = Object.fromEntries(Object.entries(version ? spelled(its, version) : {}).filter(([name]) => !turned[name]))
  const since = Object.entries(turned).filter(([name, its]) => its.held && !['idea', 'prompt'].includes(name)).map(([name, its]) => [name, its.to])
  return { sheet: desk.sheet?.id, on: version?.id, held: { ...touched, ...version?.touched.includes('model') && { model: version.choice }, ...Object.fromEntries(since), words: turned.idea?.to ?? version?.idea ?? '' } }
}

export function rest(sheet) {
  const drawn = sheet.versions.filter(version => version.picture)
  const shown = drawn.find(version => version.id === sheet.now) ?? drawn.at(-1)
  const known = { id: sheet.id, title: sheet.title, picture: shown?.id ?? '', file: shown?.picture ?? '', number: shown?.rating?.best ?? 0 }
  const place = desk.sheets.findIndex(other => other.id === sheet.id)
  if (place < 0) desk.sheets.unshift(known)
  else desk.sheets[place] = known
}
