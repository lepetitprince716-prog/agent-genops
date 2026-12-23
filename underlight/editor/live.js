import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { hands } from '/underlight/page/hands.js'
import { ask, hear } from './hub.js'
import { inRows, lampsHere } from './lamps.js'
import { showPicture } from './moment.js'
import { current, facts, fields, isBroken, keep, open, refresh, strengths, unwritten, valueOf, widget, wordFor, worn } from './sheet.js'
import { front, quietly, standing } from './table.js'

const PERSON = 'person', WORDS = ['idea', 'prompt'], TYPED = 700, LOOK = 250
const plain = value => ['number', 'string', 'boolean'].includes(typeof value)
const same = (one, other) => typeof one === 'number' && typeof other === 'number' ? Math.abs(one - other) < 1e-6 : JSON.stringify(one ?? null) === JSON.stringify(other ?? null)
const tracker = () => app.extensionManager.workflow?.activeWorkflow?.changeTracker

/** What this page last put on the sheet or saw there. Whatever differs from it was turned by the person. */
let seen = {}, reading = false, down = false, typed = 0, beat = 0, news = null
const acts = new Set()

const table = hands({
  holds: () => down,
  changed: answered => show(answered),
  async send(message) {
    try {
      return await ask('turn_by_hand', { ...message, card: current()?.card ?? '', exactly: true })
    } catch (error) {
      return error.trouble ? { refused: error.trouble } : null
    }
  }
})

/** The notes of the file whose values are known. While ComfyUI puts another one on the canvas nobody's hand is read from it. */
let last = null
const isKept = () => Boolean(current()?.version && facts()?.on_top) && current() === last

/** The names of the values of this sheet that are one number, word or switch, and are the same on the canvas. */
const names = () => [...Object.keys(current().recipe.bind ?? {}).filter(name => !WORDS.includes(name) && !facts()?.stands_for?.includes(name) && plain(current().settings[name]) && fields(name).length), ...Object.keys(unwritten())]

function onCanvas() {
  const mark = current(), now = Object.fromEntries(names().map(name => [name, valueOf(name)]))
  const prompt = String(fields('prompt')[0]?.value ?? '')
  if (mark.settings.styles?.length) now.styles = worn()
  const lamps = lampsHere()
  if (lamps) now.lamps = lamps
  return { ...now, prompt, idea: mark.idea ?? prompt }
}

function set(name, value) {
  if (name === 'styles') return strengths().forEach((its, place) => its.forEach(field => value[place]?.name === current().settings.styles[place].name && turnField(field, value[place].strength)))
  if (name === 'lamps') return Object.entries(inRows(value)).forEach(([row, to]) => fields(row).forEach(field => turnField(field, to)))
  for (const field of fields(name)) turnField(field, wordFor(name, value))
}

function turnField(field, value) {
  if (field.value === value) return
  field.value = value
  field.callback?.(value)
}

/** What the sheet starts with when nothing is turned. */
const start = () => ({ ...unwritten(), ...facts().document.extra.underlight.settings, ...facts().back, idea: facts().document.extra.underlight.idea, prompt: facts().words })

/** The words with everything the sheet notes about them. An idea nobody has written for the model yet is its own prompt, and the old prompt is struck out. */
function words(turned) {
  const its = facts().document.extra.underlight, from = { idea: its.idea, prompt: facts().words, written_by: its.written_by ?? '', wrote: its.wrote ?? '', older: null }
  const { idea, prompt } = turned
  if (!idea && !prompt) return from
  if (prompt && prompt.by !== PERSON) return { idea: idea?.to ?? from.idea, prompt: prompt.to, written_by: prompt.by, wrote: '', older: null }
  if (prompt?.to === from.prompt) return { ...from, idea: idea?.to ?? from.idea }
  if (prompt) return { idea: idea?.to ?? from.idea, prompt: prompt.to, written_by: idea ? '' : from.written_by, wrote: idea ? '' : from.wrote || from.prompt, older: null }
  return { idea: idea.to, prompt: facts().lead + idea.to.trim(), written_by: '', wrote: '', older: from.written_by ? { idea: from.idea, prompt: from.prompt, by: from.written_by, wrote: from.wrote } : null }
}

/** What has to change on the sheet to show what is turned. Values under this page's own hand are left alone. */
function due(turned) {
  const from = start(), now = onCanvas(), acts = []
  for (const name of Object.keys(now)) {
    if (WORDS.includes(name) || table.own(name)) continue
    const want = turned[name] ? turned[name].to : from[name]
    if (want !== undefined && !same(want, now[name]) && !same(want, seen[name])) acts.push(() => set(name, want))
  }
  const { prompt, ...notes } = words(turned)
  if (!WORDS.some(table.own) && (prompt !== now.prompt || notes.idea !== now.idea)) acts.push(() => (Object.assign(current(), notes, { prompt }), set('prompt', prompt)))
  return acts
}

/** Yellow and the button ask the facts of the sheet; what an AI turned is not the person's. */
function note() {
  const laid = facts(), { turned } = table.news()
  laid.held ??= laid.touched
  const mine = Object.keys(turned).filter(name => turned[name].held), its = Object.keys(turned).filter(name => !turned[name].held)
  laid.touched = [...new Set([...laid.held, ...mine])]
  laid.free = { ...start(), ...Object.fromEntries(its.map(name => [name, turned[name].to])) }
}

const isResting = () => !down && !table.busy() && Date.now() - typed > TYPED
/** Whoever writes on the sheet may stop to think. Their field stays until they turn to something else, and another window is something else too. */
const isWriting = () => Boolean(document.activeElement?.matches('.lg-node :is(textarea, input:not([type=range], [type=checkbox], [type=radio]))')) && document.hasFocus()
const isFree = () => isResting() && !isWriting()

function show(answered) {
  if (!isKept() || table.news().sheet !== current().sheet) return
  const { turned, outside } = table.news(), laid = facts()
  if (table.news().version && table.news().version !== current().version) return
  const model = turned.model?.to ?? laid.drew_with
  const dressed = ['styles', 'base'].some(name => turned[name] && !same(bare(turned[name].to), bare(current().settings[name])))
  const undressed = laid.dressed && !turned.styles && !turned.base
  if (model !== current().choice || (!same(outside, laid.outside) && !rulersStand()) || dressed || undressed) return soon(relay, isFree)
  note()
  readHand()
  // While somebody else's hand is still moving the step of undo waits for it. Then it is one.
  answered ? place(turned, quietly) : place(turned, news?.still ? act => act() : step)
  refresh()
  tell()
}

const step = act => { act(); tracker()?.captureCanvasState?.() }

function place(turned, how) {
  const acts = due(turned)
  if (acts.length) how(() => { acts.forEach(act => act()); seen = onCanvas() })
}

/** Nothing worn is written in several ways. */
const bare = worn => Array.isArray(worn) && worn.length ? worn.map(({ strength, ...style }) => style) : worn?.length ? worn : null

/** While our rulers stand on the sheet nobody sees which of ComfyUI's own rows lie outside. The file gets the new ones the next time it is opened, and no sheet blinks for them now. */
const rulersStand = () => 'ulKnobs' in document.documentElement.dataset

let waiting = 0, waits = null
/** Laying the sheet anew takes its fields away, so it waits until no hand is on them. */
function soon(act, may = isResting) {
  clearTimeout(waiting)
  waits = act
  waiting = setTimeout(() => may() ? (waits = null, act()) : soon(act, may), 60)
}

/** A new version that waits until the person stops writing on this one, or null. */
let coming = null
export const came = () => coming && coming.id !== current()?.version ? { drawing: ['waiting', 'drawing'].includes(coming.state) } : null
function comes(version) {
  coming = version
  tell()
}

/** The button draws what stands here now. What somebody put on this version goes along; another version makes way for the picture that is begun. */
export async function beforeDrawing() {
  const act = waits
  clearTimeout(waiting)
  waits = null
  if (act !== relay) return coming && comes(null)
  await allTold()
  await relay()
}

async function relay() {
  const mark = current(), { turned } = table.news()
  if (!mark) return
  const dress = Object.fromEntries(['styles', 'base'].filter(name => turned[name]).map(name => [name, turned[name].to]))
  const laid = await open(mark.sheet, mark.version, Object.keys(dress).length ? { settings: dress } : {})
  laid.dressed = Object.keys(dress).length > 0
}

/** The versions there were when this one was laid. Those that are none of them came while somebody was at work on it. */
let laidAs = '', older = new Set()
function isLater(paper, { sheet, version }, { id }) {
  if (laidAs !== `${sheet}/${version}`) {
    laidAs = `${sheet}/${version}`
    older = new Set(paper.versions.map(one => one.id).filter(one => one === version || one !== id))
  }
  return !older.has(id)
}

/** The sheet as the server has it: a new version, a picture, something given back. */
export async function follow(paper) {
  const mark = current(), top = paper.versions.find(version => version.id === paper.now)
  if (!mark || paper.id !== mark.sheet || !top?.choice) return
  news = null
  const later = isLater(paper, mark, top)
  if (top.id !== mark.version || !facts()) return soon(() => arrive(paper, top, later))
  if (coming) {
    clearTimeout(waiting)
    waits = null
    comes(null)
  }
  const laid = facts()
  reworded(laid, top)
  laid.back = top.given_back
  laid.state = top.state
  laid.held = [...top.touched, ...(laid.held ?? laid.touched).filter(name => name === 'prompt')]
  table.take({ sheet: paper.id, version: top.id, turned: top.turned, outside: paper.outside, turns: paper.turns })
  show()
  shows(top, paper)
}

/** The sentence was put into English while its picture is being drawn. */
function reworded(laid, { prompt, written_by, wrote }) {
  if (prompt === laid.words) return
  Object.assign(laid.document.extra.underlight, { prompt, written_by, wrote })
  laid.words = prompt
}

const before = ({ versions }, { id, source }) => versions.find(one => one.id === source && one.picture) ?? versions.slice(0, versions.findIndex(one => one.id === id)).findLast(({ picture }) => picture)

/** The finished picture, or the one before it where this one did not come: ComfyUI took that one away when it began. */
function shows(top, paper) {
  const its = isBroken(top) ? before(paper, top) : top, file = its?.pieces?.find(({ kind, file }) => kind === 'clip' && file)?.file ?? its?.picture
  if (its?.state !== 'done' || !file || its === top && current().shown?.filename === file.split('/').pop()) return
  const [filename, ...folders] = file.split('/').reverse()
  quietly(() => { current().shown = { filename, subfolder: folders.reverse().join('/'), type: 'output' } })
  facts().document.extra.underlight.shown = current().shown
  showPicture(current().shown)
}

const built = ({ card, choice, parts, recipe, settings }) => ({ card, choice, parts, bind: recipe.bind, cards: rulersStand() ? [] : Object.values(recipe.cards ?? {}).map(({ show }) => show), worn: [bare(settings.styles), settings.base] })

/** A new version that is built like the one in front is taken over where it lies, value by value; what the person turned meanwhile stays theirs. */
async function arrive(paper, top, later) {
  const mark = current(), { id } = top, sheet = paper.id
  if (mark?.sheet !== sheet) return
  if (mark.version === id) return shows(top, paper)
  // a picture that was given up meanwhile is no version any more, and the news of what lies there now is on its way
  const laid = await ask('lay_sheet', { sheet, version: id }).catch(error => { if (!error.trouble) throw error })
  if (!laid || current() !== mark) return
  // a quick picture is finished while its sheet is still being asked for
  if (mark.version === id) return shows(top, paper)
  if (!isResting()) return soon(() => arrive(paper, top, later))
  const its = laid.document.extra.underlight
  readHand()
  if (!same(built(its), built(mark))) {
    if (isFree()) {
      const written = later ? writtenFor(its) : {}
      await open(sheet, id)
      // what was written on the version before goes along, as it does onto one that is built like it
      if (current()?.version === id && Object.keys(written).length) table.turn(written, { still: false })
      return
    }
    soon(() => arrive(paper, top, later), isFree)
    return comes(top)
  }
  const before = onCanvas(), known = table.news(), turned = known.version === id && known.turns > laid.turns ? known.turned : laid.turned
  keep(laid)
  quietly(() => {
    const { idea, prompt, recipe, ...rest } = its // the rows on the canvas are still those of the recipe it was laid by
    Object.assign(mark, rest, { older: null, idea: before.idea, prompt: before.prompt })
    seen = onCanvas()
  })
  place({}, quietly)
  if (!same(before, onCanvas()) || Object.keys(turned).length) forgetSteps()
  const theirs = {}
  for (const [name, its] of Object.entries(turned)) {
    theirs[name] = its
    place(theirs, step)
  }
  table.take({ sheet, version: id, turned: laid.turned, outside: laid.outside, turns: laid.turns })
  show()
  showPicture(current().shown)
}

/** A step back never leads behind a version of somebody else. What the person turned since is a step each. */
function forgetSteps() {
  const its = tracker()
  if (!its) return
  its.undoQueue.length = its.redoQueue.length = 0
  its.reset?.(JSON.parse(JSON.stringify(front().serialize())))
}

/** What the person turned on the canvas since the last look, wherever they turned it: a field, a ruler, a step back. */
export function readHand() {
  if (!isKept() || table.news().sheet !== current().sheet) return
  const now = onCanvas(), turned = Object.keys(now).filter(name => !same(now[name], seen[name]))
  if (!turned.length || reading) return
  reading = true
  seen = now
  const values = Object.fromEntries(turned.filter(name => !WORDS.includes(name)).map(name => [name, now[name]]))
  if (turned.some(name => WORDS.includes(name))) Object.assign(values, wordsOf(now))
  table.turn(values, { still: down })
  reading = false
  refresh()
  tell()
}

/** The words of the person that a version which came after this one does not have. Those for the model go along to the same model only. */
function writtenFor(next) {
  const now = onCanvas(), written = wordsOf(now), from = start()
  return {
    ...now.idea !== from.idea && now.idea !== next.idea && written.idea && { idea: now.idea },
    ...now.prompt !== from.prompt && now.prompt !== next.prompt && next.choice === current().choice && written.prompt && { prompt: now.prompt }
  }
}

/** Words nobody wrote for the model are sent as the idea alone. */
function wordsOf({ idea, prompt }) {
  const isBare = prompt.trim() === (facts().lead + idea.trim()).trim() && prompt !== facts().words
  const newIdea = idea !== facts().document.extra.underlight.idea || table.news().turned.idea
  return idea.trim() ? { ...newIdea && { idea }, ...!isBare && { prompt } } : {}
}

/** Change values as part of ours, not of the person's hand, such as a new seed for another try. */
export function notByHand(act) {
  readHand()
  act()
  if (isKept()) seen = onCanvas()
}

/** `{ cfg: { value, was, by, why, held, turned, outside } }` for the sheet in front. */
export function values() {
  if (!current() || !facts()) return {}
  const { turned } = table.news(), now = onCanvas(), from = start(), shown = current().recipe.cards ?? {}
  const lies = new Set(outside() ?? Object.values(shown).flatMap(({ show = [] }) => show.map(({ control }) => control)))
  return Object.fromEntries(Object.entries({ ...now, model: current().choice }).map(([name, value]) => {
    const its = turned[name], was = its ? its.was : name === 'model' ? value : from[name], mine = table.own(name)
    return [name, { value: mine?.value ?? value, was, by: mine ? PERSON : its?.by ?? '', why: mine ? '' : its?.why ?? '', held: Boolean(mine) || facts().touched.includes(name), turned: Boolean(its || mine) || !same(value, was), outside: lies.has(name) }]
  }))
}

/** The person's hand turns values. `still` while the finger is down. */
export function turn(given, { still = false } = {}) {
  if (!isKept()) return Object.entries(given).forEach(([name, value]) => set(name, value))
  for (const [name, value] of Object.entries(given)) if (name !== 'model') set(name, value)
  seen = onCanvas()
  table.turn(given, { still })
  refresh()
  tell()
}

/** Exactly these lie on the sheet to be turned. None: those of the card. */
export const layOut = names => table.layOut(names?.length ? names : ['usual'])
/** What somebody laid out here, or null for what the card brings. */
export const outside = () => isKept() && table.news().sheet === current().sheet ? table.news().outside : facts()?.outside ?? null

/** Until the server knows everything this page's own hand has turned. */
export async function allTold() {
  readHand()
  for (let left = 60; left && table.names().length; left--) await new Promise(done => setTimeout(done, 50))
}

/** `act(values)` now and whenever a value has changed. Returns a function that ends it. */
export function heed(act) {
  acts.add(act)
  act(values())
  return () => acts.delete(act)
}

function tell() {
  const now = values()
  for (const act of acts) {
    try {
      act(now)
    } catch (error) {
      console.error('Underlight', error)
    }
  }
}

/** After a lost connection, a sleep or a long load nobody knows what was missed. The others hear the answer as if it were news. */
export async function readAgain() {
  const mark = current()
  if (!mark?.sheet || !mark.version) return
  try {
    const sheet = await ask('read_sheet', { sheet: mark.sheet })
    await follow(sheet)
    api.dispatchEvent(new CustomEvent('underlight', { detail: { kind: 'sheet', sheet, again: true } }))
  } catch (error) {
    if (!error.trouble) setTimeout(readAgain, 2000)
  }
}

hear(told => {
  if (told.kind === 'sheet') return told.again || follow(told.sheet)
  if (told.kind !== 'turned' || told.sheet !== current()?.sheet) return
  news = told
  table.take(told)
})
api.addEventListener('reconnected', readAgain)
document.addEventListener('visibilitychange', () => document.hidden || readAgain())
document.addEventListener('resume', readAgain)

const later = () => beat && setTimeout(readHand)
for (const event of ['input', 'change', 'click', 'wheel', 'keyup', 'pointermove']) document.addEventListener(event, told => { if (event !== 'pointermove' || down) later() }, { capture: true, passive: true })
document.addEventListener('input', () => { typed = Date.now() }, true)
document.addEventListener('pointerdown', () => { down = true }, true)
for (const event of ['pointerup', 'pointercancel', 'blur']) window.addEventListener(event, () => { down = false; setTimeout(() => (readHand(), table.rest())) }, true)

standing((sheets, why) => {
  clearInterval(beat)
  beat = why === 'left' ? 0 : setInterval(readHand, LOOK)
  if (why === 'left' || !current()) return
  if (why === 'level') return laidOutByHand()
  if (why !== 'open' && why !== 'tab') return
  const mark = current(), before = last
  last = mark
  if (tracker()?._restoringState && before?.sheet === mark.sheet) {
    // A step back or forward: the version stays, and what is different now is what the person turned with it.
    if (mark.version !== before.version) Object.assign(mark, JSON.parse(JSON.stringify(before)), { idea: mark.idea, prompt: mark.prompt, written_by: mark.written_by, wrote: mark.wrote, older: mark.older })
    if (!same(shape(mark), shape(before))) return soon(relay, isFree)
    return readHand()
  }
  if (!isKept()) return
  const laid = facts()
  table.take({ sheet: '', version: '', turned: {}, turns: -1 })
  seen = onCanvas()
  table.take({ sheet: mark.sheet, version: mark.version, turned: laid.turned ?? {}, outside: laid.outside, turns: laid.turns ?? 0 })
  if (why === 'tab' || !mark.shown) readAgain()
})
const shape = ({ choice, recipe }) => [choice, Object.values(recipe.cards ?? {}).map(({ show }) => show)]

/** ComfyUI's own menu puts a value outside too. The file of a picture that goes in always lies there and is none of these. */
const lying = () => names().filter(name => widget(name) && !/^Load/.test(widget(name).node.type))
function laidOutByHand() {
  if (!isKept()) return
  const shown = Object.values(current().recipe.cards ?? {}).flatMap(({ show = [] }) => show.map(({ control }) => control)).filter(name => names().includes(name))
  const lies = lying()
  if (shown.length !== lies.length || shown.some(name => !lies.includes(name))) table.layOut([...shown.filter(name => lies.includes(name)), ...lies.filter(name => !shown.includes(name))])
}
