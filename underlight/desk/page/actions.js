import { settle } from './dom.js'
import { ask, told } from './server.js'
import { desk, drawnFromWords, followTop, model, nameOf, rest, show, top } from './state.js'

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
    history.replaceState(null, '', sheet ? `#${sheet.id}` : location.pathname + location.search)
    show()
  }
  arrives ? settle(async () => { change(); await null }) : change()
}

export async function lift(id) {
  desk.unsent = desk.letterOut = false
  const known = desk.heard[id]
  const sheet = await act('read_sheet', { sheet: id })
  if (sheet) lay(sheet, known)
}

export function newSheet(card = desk.card) {
  desk.unsent = desk.letterOut = false
  desk.trouble = null
  Object.assign(desk, { card, hand: '', next: '', open: '', turning: false })
  lay(null)
  if (desk.card === card) return
  Object.assign(desk, { card, touched: {}, model: '' })
  show()
}

const wanted = () => ({ idea: desk.words.trim(), card: desk.card.id, model: desk.model, settings: desk.touched, sheet: desk.sheet?.id ?? '' })

async function send(name, given) {
  desk.sending = true
  show()
  const drawn = await act(name, given)
  desk.sending = false
  if (drawn) {
    desk.unsent = desk.letterOut = desk.turning = desk.connecting = false
    desk.next = desk.hand = ''
    desk.slipOn = desk.lampOn = desk.lettersOn = desk.coloursOn = desk.linesOn = desk.savingOn = ''
    if (drawn.sheet !== desk.sheet?.id) await lift(drawn.sheet)
    followTop()
  }
  show()
  return drawn
}

export async function draw() {
  if (!desk.words.trim() || desk.sending) return
  await sendOrKeep('draw', wanted())
}

/** The card that follows what is said about a whole picture, once there is one. */
export const changer = () => desk.cards.find(card => card.envelope === 'change' && Object.values(card.takes).sort().join() === 'picture,words' && card.models.some(model => model.writing))

/** What is written under a picture changes it. Without a card that can, the whole picture is drawn anew from both. */
export async function goOn() {
  const next = desk.next.trim(), card = changer()
  if (!next || desk.sending) return
  if (card) return sendOrKeep('draw', { idea: next, card: card.id, sheet: desk.sheet.id, settings: {} })
  const before = desk.words.trim().replace(/[。.,，、]$/, ''), dense = /[\u3040-\u30ff\u4e00-\u9fff]/.test(before)
  await sendOrKeep('draw', { ...wanted(), idea: [before, next].filter(Boolean).join(dense ? '，' : ', ') })
}

/** A card with a picture in the hand. What it works on is the picture on top. */
export const drawWith = (card, given) => sendOrKeep('draw', { card: card.id, sheet: desk.sheet.id, settings: {}, ...given, idea: given.idea || drawnFromWords(top())?.idea || desk.sheet.title })

/** While a model is on its way, an idea for it needs no second question. */
export async function sendOrKeep(name, given) {
  if (await send(name, given) || desk.trouble?.code !== 'model_missing') return
  if (Object.values(desk.tasks).some(task => task.state === 'running')) await keepForLater(name, given)
}

function sameAgain() {
  const { idea, card, choice, settings, touched } = top()
  return {
    idea, card, model: touched.includes('model') ? choice : '', sheet: desk.sheet.id,
    settings: Object.fromEntries(touched.filter(name => name !== 'model').map(name => [name, settings[name]]))
  }
}

export const again = () => { desk.unsent = false; return sendOrKeep('draw', sameAgain()) }

export const redraw = () => { desk.unsent = false; return sendOrKeep('draw', { ...sameAgain(), exactly: true }) }

export function answered(answer) {
  const { given, model: written_for } = desk.letterFor ?? { given: wanted(), model: model() }
  return sendOrKeep('take_answer', { ...given, answer, written_for })
}

export const waysToChange = async version => (await ask('ways_to_change', { sheet: desk.sheet.id, version: version.id })).result?.ways

/** What the slip of tracing paper gives back: a drawing over the picture, what should be there, and the model and the denoise if they chose them. */
export async function changePlace(version, { drawing, words, model, denoise }) {
  const marked = await act('mark_drawn', { sheet: desk.sheet.id, version: version.id, drawing })
  if (marked) await sendOrKeep('draw', { idea: words, card: desk.circle, ...model && { model }, sheet: desk.sheet.id, settings: { mark: marked.mark, ...denoise && { denoise } } })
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

/** `tool` names the field that holds which picture it lies on. The keyboard goes along: onto the tool, and back to the head of the picture. */
export async function hold(tool, on) {
  desk[tool] = on
  show()
  await null
  const place = on ? document.querySelector('#stage .on-top > *')?.shadowRoot?.querySelector('[tabindex]') : document.querySelector('.picture .act')
  place?.focus({ preventScroll: true })
}

export async function copyLetter(given = wanted(), wantedModel = model()) {
  const written = await act('write_letter', { idea: given.idea, card: given.card, model: wantedModel })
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

async function keepForLater(name, given) {
  const kept = await act('draw_when_ready', { do: name, given })
  if (kept) { desk.waiting = kept.waiting; desk.slipOn = desk.hand = ''; desk.unsent = desk.letterOut = false }
  show()
}

export async function forget() {
  await act('forget_waiting')
  desk.unsent = true
  desk.waiting = null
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
    if (repair.with.card === desk.card.id) desk.model = repair.with.model
    desk.unsent = true
    return sendOrKeep('draw', { ...repair.with, settings: changed(repair.with.settings) })
  }
  const done = await act(repair.do, repair.with)
  if (!done) return
  if (trouble.code === 'model_missing' && ['draw', 'take_answer'].includes(trouble.tried)) await keepForLater(trouble.tried, trouble.given)
}

export async function reply(question, yes) {
  desk.questions = desk.questions.filter(other => other.id !== question.id)
  show()
  await act('answer_request', { id: question.id, yes })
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
