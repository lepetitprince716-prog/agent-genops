import { settle } from './dom.js'
import { allTold, follow } from './live.js'
import { ask, told } from './server.js'
import { desk, drawnFromWords, filmOf, followTop, isWall, model, mover, nameOf, onlyWords, rest, show, top } from './state.js'

export async function act(name, given = {}) {
  const answer = await ask(name, given)
  if (answer.ok) desk.trouble = null
  else if (answer.closed) desk.closed = true
  else desk.trouble = { ...answer.trouble, tried: name, given }
  show()
  return answer.ok ? answer.result : null
}

/** `known` is what the websocket had last told of the sheet when it was asked for. Whatever it told since then is newer than the answer. */
export function lay(sheet, known = desk.heard[sheet?.id]) {
  const arrives = sheet?.id !== desk.sheet?.id || sheet?.versions.length !== desk.sheet?.versions.length
  const change = () => {
    desk.sheet = sheet = desk.heard[sheet?.id] === known ? sheet : desk.heard[sheet.id]
    followTop()
    follow()
    history.replaceState(null, '', sheet ? `#${sheet.id}` : location.pathname + location.search)
    show()
  }
  arrives ? settle(async () => { change(); await null }) : change()
}

/** What was written under a picture and not sent waits with its sheet. */
const unsaid = new Map()
/** The same for the empty sheet. */
let unwritten = ''

export async function lift(id, { stay = false } = {}) {
  if (!stay && !desk.sheet && desk.unsent) unwritten = desk.words.trim()
  if (!stay) desk.unsent = desk.letterOut = false
  const known = desk.heard[id]
  const sheet = await act('read_sheet', { sheet: id }), from = desk.sheet?.id
  if (!sheet) return
  if (!stay && id !== from) {
    unsaid.set(from, desk.next)
    desk.next = unsaid.get(id) ?? ''
  }
  lay(sheet, known)
}

/** `words` go along onto the empty sheet. */
export function newSheet(card = desk.card, words = '') {
  desk.unsent = desk.letterOut = false
  desk.trouble = null
  Object.assign(desk, { card, under: desk.sheet?.id ?? desk.under, hand: '', next: '', open: '', turning: false, writing: true, carried: words || unwritten })
  unwritten = ''
  lay(null)
}

/** What the words on an empty desk ask for. A name of somebody who is known here calls for them. */
export function wanted() {
  const given = { idea: desk.words.trim(), card: desk.card.id, model: desk.model, settings: desk.touched, sheet: desk.sheet?.id ?? '' }
  return desk.called?.(given) ?? given
}

async function send(name, given) {
  desk.sending = true
  show()
  const drawn = await act(name, given)
  desk.sending = false
  if (drawn) {
    desk.unsent = desk.letterOut = desk.connecting = false
    desk.next = desk.hand = ''
    desk.slipOn = desk.lampOn = desk.lettersOn = desk.coloursOn = desk.linesOn = desk.partsOn = desk.largerOn = desk.paperOn = desk.gradeOn = desk.movesOn = desk.rowOn = desk.apartOn = desk.keepsOn = desk.savingOn = ''
    if (drawn.sheet !== desk.sheet?.id) await lift(drawn.sheet)
    followTop()
  }
  show()
  return drawn
}

export async function draw() {
  if (!desk.words.trim() || desk.sending) return
  await allTold()
  await sendOrKeep('draw', wanted())
}

/** The card that follows what is said about a whole picture, once there is one. */
export const changer = () => isWall(top()) || filmOf(top()) ? undefined : desk.cards.find(card => card.envelope === 'change' && Object.values(card.takes).filter(what => what !== 'example').sort().join() === 'picture,words' && card.models.some(model => model.writing))

/** What is written under a picture changes it. Without a card that can, the whole picture is drawn anew from both. */
export async function goOn() {
  const next = desk.next.trim(), card = mover(top()) ?? changer()
  if (!next || desk.sending) return
  if (card) return sendOrKeep('draw', { idea: next, card: card.id, sheet: desk.sheet.id, settings: {} })
  const before = desk.words.trim().replace(/[。.,，、]$/, ''), dense = /[\u3040-\u30ff\u4e00-\u9fff]/.test(before)
  await sendOrKeep('draw', { ...wanted(), idea: [before, next].filter(Boolean).join(dense ? '，' : ', ') })
}

/** The same words as a picture of their own, in the shape and with the model of this one. */
export function drawNew() {
  const card = desk.cards.find(onlyWords), same = card === desk.card
  return sendOrKeep('draw', { idea: desk.next.trim(), card: card.id, model: same ? desk.model : '', settings: same ? desk.touched : {}, sheet: '' })
}

/** A card with a picture in the hand. What it works on is the picture on top. */
export const drawWith = (card, given) => sendOrKeep('draw', { card: card.id, sheet: desk.sheet?.id ?? '', settings: {}, ...given, idea: given.idea || drawnFromWords(top())?.idea || desk.sheet.title })

/** While a model is on its way, an idea for it needs no second question. With `told` the button said what has to be fetched first, and one press does both. */
export async function sendOrKeep(name, given, told = false) {
  const drawn = await send(name, given)
  if (drawn || desk.trouble?.code !== 'model_missing') return drawn
  const first = told && desk.trouble.repairs.find(repair => repair.do === 'get_ready')
  if (first) return fetchFirst(first.with.model, given, name)
  if (Object.values(desk.tasks).some(task => task.state === 'running')) await keepForLater(name, given)
}

const asDrawn = () => ({ idea: top().idea, card: top().card, sheet: desk.sheet.id })

export const again = () => { desk.unsent = false; return sendOrKeep('draw', { ...asDrawn(), once_more: true }) }

export function redraw() {
  const { choice, settings, touched } = top()
  desk.unsent = false
  return sendOrKeep('draw', { ...asDrawn(), exactly: true, model: touched.includes('model') ? choice : '', settings: Object.fromEntries(touched.filter(name => name !== 'model' && name in settings).map(name => [name, settings[name]])) })
}

export function answered(answer) {
  if (desk.speaks) return desk.speaks.answered(answer)
  const { given, model: written_for } = desk.letterFor ?? { given: wanted(), model: model() }
  return sendOrKeep('take_answer', { ...given, answer, written_for })
}

export const waysToChange = async version => (await ask('ways_to_change', { sheet: desk.sheet.id, version: version.id })).result?.ways

/** What the slip of tracing paper gives back: a drawing over the picture, what should be there, and the model and the denoise if they chose them. */
export async function changePlace(version, { drawing, words, model, denoise, gone }) {
  const marked = await act('mark_drawn', { sheet: desk.sheet.id, version: version.id, drawing })
  if (marked) await sendOrKeep('draw', { idea: words, card: desk.circle, ...gone && { gone }, ...model && { model }, sheet: desk.sheet.id, settings: { mark: marked.mark, ...denoise && { denoise } } }, true)
}

/** The lamp is held over the picture without lamps, also when a lit one lies on top. */
export async function takeLamp(version, wait) {
  const taken = await act('take_lamp', { sheet: desk.sheet.id, version: version.id, wait })
  if (!taken) return null
  const { width, height } = desk.sheet.versions.find(other => other.id === taken.version)
  return { ...taken, width, height, name: nameOf(desk.sheet.id, taken.version) }
}

export async function shine(version, given) {
  return (await act('shine', { sheet: desk.sheet.id, version, ...given }))?.picture
}

export const askForLight = async wish => (await act('ask_for_light', { wish }))?.letter

/** The lamp says itself when an answer holds none, so nothing is put on the table. */
export async function lampsInAnswer(answer) {
  const read = await ask('lamps_in_answer', { answer })
  return read.ok ? read.result : null
}

export async function keepLight(version, { lamps, background }) {
  const named = await act('name_light', { lamps })
  if (named) await sendOrKeep('draw', { idea: named.words, card: desk.light, sheet: desk.sheet.id, settings: { picture: version, lamps, background } })
}

export async function copyLetter(given = wanted(), wantedModel = model()) {
  const written = await (desk.speaks?.letter() ?? act('write_letter', { idea: given.idea, card: given.card, model: wantedModel, sheet: given.sheet ?? '' }))
  if (!written) return
  desk.letterText = null
  desk.connecting = true
  try {
    await navigator.clipboard.writeText(written.letter)
  } catch {
    desk.letterText = written.letter
  }
  desk.letterFor = { given, model: wantedModel }
  desk.letterOut = true
  show()
  await null
  document.getElementById('answer')?.focus()
}

/** What is missing comes first. An idea that is there already is drawn when it has come. */
export async function fetchFirst(model, given, name = 'draw') {
  if (desk.sending) return
  desk.sending = true
  show()
  const begun = await act('get_ready', { model })
  desk.sending = false
  if (begun && given?.idea) await keepForLater(name, given)
  show()
}

async function keepForLater(name, given) {
  const kept = await act('draw_when_ready', { do: name, given })
  if (kept) { desk.waiting = kept.waiting; desk.slipOn = desk.partsOn = desk.largerOn = desk.paperOn = desk.gradeOn = desk.movesOn = desk.rowOn = desk.apartOn = desk.hand = ''; desk.unsent = desk.letterOut = false }
  show()
}

/** The model a repair offered is not the person's choice until something was drawn with it. */
let modelBefore = null

export async function forget() {
  await act('forget_waiting')
  desk.unsent = true
  desk.waiting = null
  if (modelBefore !== null) desk.model = modelBefore
  modelBefore = null
  show()
}

/** A question that is closed leaves everything as it was before it. */
export function dismiss() {
  desk.trouble = null
  if (modelBefore !== null) {
    Object.assign(desk, { model: modelBefore, unsent: false })
    modelBefore = null
    followTop()
  }
  show()
}

export const stop = id => act('stop', { id })

export async function putOnTop(version) {
  if (!desk.sheet || version === desk.sheet.now) return
  desk.unsent = false
  const sheet = await act('put_on_top', { sheet: desk.sheet.id, version })
  if (sheet) { rest(sheet); lay(sheet) }
}

export function flip(step) {
  const versions = desk.sheet?.versions ?? []
  const next = versions[versions.findIndex(version => version.id === desk.sheet.now) + step]
  if (next) putOnTop(next.id)
}

/** A repair names every setting. Only what differs from the sheet is the person's; what is not named any more is taken off. */
function changed(settings) {
  const before = top()?.settings ?? {}
  const kept = Object.entries(settings).filter(([name, value]) => name in desk.touched || JSON.stringify(value) !== JSON.stringify(before[name]))
  return { ...(before.base && !settings.base && { base: '' }), ...Object.fromEntries(kept) }
}

/** Do what a trouble offers. What failed because a model was missing is drawn once the model is there. */
export async function repair(trouble, repair, openDrawer) {
  if (repair.do === 'check_computer') return openDrawer('computer')
  if (repair.do === 'list_packs') return openDrawer('packs')
  if (repair.do === 'write_letter') { desk.trouble = null; return copyLetter(trouble.given, repair.with.model) }
  if (repair.do === 'make') {
    desk.unsent = true
    modelBefore = desk.model
    return sendOrKeep('draw', { ...repair.with, settings: changed(repair.with.settings) })
  }
  const done = await act(repair.do, repair.with)
  if (!done) return
  if (trouble.code === 'model_missing' && ['draw', 'take_answer'].includes(trouble.tried)) await keepForLater(trouble.tried, trouble.given)
}

/** `answer`: `yes`, or `choice` from 1, or `words`. */
export async function reply(question, answer) {
  desk.questions = desk.questions.filter(other => other.id !== question.id)
  if (answer.words) desk.next = ''
  if (question.choices) desk.guest = { ...desk.guest, doing: null }
  show()
  await act('answer_request', { id: question.id, ...answer })
}

export async function choose(chosen) {
  if (chosen.language) {
    // an address may name a language, and what the person chooses here is worth more
    const address = new URL(location)
    address.searchParams.delete('language')
    history.replaceState(null, '', address)
  }
  Object.assign(desk, chosen)
  show()
  // not through act(), which takes a trouble away: how the page looks repairs nothing
  const answer = await ask('choose', chosen)
  if (answer.ok) return
  if (answer.closed) desk.closed = true
  else desk.trouble = { ...answer.trouble, tried: 'choose', given: chosen }
  show()
}

export const progressOf = version => desk.progress[nameOf(desk.sheet.id, version.id)]
export { told, top }
