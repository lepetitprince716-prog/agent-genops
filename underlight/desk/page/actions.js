import { settle } from './dom.js'
import { allTold, follow } from './live.js'
import { ask, told } from './server.js'
import { made } from './begun.js'
import { belongsToFeed, comesHome, likeNow, sent, setsOut } from './at_feed.js'
import { comesBack, staying } from './staying.js'
import { desk, filmOf, followTop, isBare, isWall, model, mover, nameOf, onlyWords, rest, show, standsOn, top, view, wordsFor } from './state.js'
import { inHand, putAway, toolOn } from './hand.js'

/** @type {Served.Ask} */
export async function act(name, given = {}) {
  asking++
  const answer = await ask(name, given)
  asking--
  if (answer.ok) desk.trouble = null
  else if (answer.closed) desk.closed = true
  else desk.trouble = { ...answer.trouble, tried: name, given }
  if (answer.ok && answer.result?.version) ownVersion(answer.result.sheet ?? given.sheet, answer.result.version)
  show()
  return answer.ok ? answer.result : null
}

let asking = 0
const without = name => desk.came.filter(one => one.name !== name)
/** What this page asked for itself is no news. */
function ownVersion(sheet, version) {
  const name = nameOf(sheet, version)
  if (desk.came.some(one => one.name === name) || sheet === desk.sheet?.id && !desk.sheet.versions.some(({ id }) => id === version)) desk.mine = name
  desk.came = without(name)
}

const versionOf = name => { const [sheet, version] = name.split('/'); return desk.heard[sheet]?.versions.find(({ id }) => id === version) }
/** What somebody else put on the desk while a tool was in the hand: the newest, until it was looked at. What comes while this page asks for something may be its own. */
export const came = () => desk.came.findLast(({ name, sure }) => (sure || !asking) && ['waiting', 'drawing', 'done', 'yours'].includes(versionOf(name)?.state)) ?? null
export const isComing = ({ name }) => ['waiting', 'drawing'].includes(versionOf(name)?.state)
export const tellOf = name => { if (name !== desk.mine) desk.came = [...without(name), { name, sure: !asking }] }
export function lookAt({ name }) {
  const [sheet, version] = name.split('/')
  desk.came = without(name)
  desk.stage = null
  return sheet === desk.sheet?.id ? putOnTop(version) : lift(sheet)
}

/** The sheet as it lies here once this is known of it. `taken`: the person laid that version on top. */
export function received(sheet, taken = false) {
  const { stays, came, sheet: its } = staying(desk.sheet, sheet, inHand() && !taken), left = desk.sheet?.id !== its?.id && desk.sheet?.id
  desk.stays = stays
  if (left) desk.came = desk.came.filter(({ name }) => !name.startsWith(`${left}/`))
  for (const id of came) if (!desk.stage || !isBare(its.versions.find(version => version.id === id))) tellOf(nameOf(its.id, id))
  if (its) desk.came = without(nameOf(its.id, its.now))
  return its
}

/** Once the tool is gone the desk hears what lies here: what was made with it, or the picture it lay on. */
let settling = false
view(async () => {
  if (!desk.stays || settling || asking || inHand()) return
  const { id, now } = desk.sheet, its = desk.heard[id], own = desk.mine.startsWith(`${id}/`)
  if (own && !versionOf(desk.mine)) return
  settling = true
  if (own && nameOf(id, its.now) === desk.mine || !comesBack(now, its, desk.wentOn === nameOf(id, its.now))) lay(its)
  else await putBack(id, now)
  settling = false
})
const putBack = (sheet, version) => act('put_on_top', { sheet, version })

/** `known` is what the websocket had last told of the sheet when it was asked for. Whatever it told since then is newer than the answer. */
export function lay(sheet, known = desk.heard[sheet?.id], taken = false) {
  if (!desk.sheet && sheet && desk.opened) setsOut()
  const arrives = sheet?.id !== desk.sheet?.id || sheet?.versions.length !== desk.sheet?.versions.length
  // somebody else got it drawn
  if (desk.trouble?.tried === 'draw' && sheet?.id === desk.sheet?.id && sheet?.versions.length > desk.sheet?.versions.length) desk.trouble = null
  const change = () => {
    desk.sheet = received(desk.heard[sheet?.id] === known ? sheet : desk.heard[sheet.id], taken)
    if (belongsToFeed(top())) desk.sheet = null
    const { carried } = desk
    followTop()
    if (!desk.sheet && !carried) comesHome()
    follow()
    history.replaceState(null, '', desk.sheet ? `#${desk.sheet.id}` : location.pathname + location.search)
    show()
  }
  // the movement lies over the whole page while it lasts, and takes every press from a tool in the hand
  return arrives && !inHand() ? settle(async () => { change(); await null }) : change()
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
  await lay(sheet, known)
}

/** `words` go along onto the empty sheet, and the `shape` of their picture. */
export function newSheet(card = desk.card, words = '', shape = '') {
  desk.unsent = desk.letterOut = false
  desk.trouble = null
  Object.assign(desk, { card, under: desk.sheet?.id ?? desk.under, hand: '', next: '', open: '', turning: false, writing: true, carried: words || unwritten, shape })
  unwritten = ''
  lay(null)
}

/** The name leads to a new sheet, as people expect of it, and what lay there is one step back. */
export function home() {
  if (desk.opened && !desk.firstStart && desk.sheet) newSheet(desk.cards.find(onlyWords))
}

/** What the words on an empty desk ask for. A name of somebody who is known here calls for them. */
export function wanted() {
  const like = likeNow()?.name, given = { idea: desk.words.trim(), card: desk.card.id, model: desk.model, settings: desk.touched, sheet: desk.sheet?.id ?? '', ...like && { like } }
  return desk.called?.(given) ?? given
}

async function send(name, given) {
  desk.sending = true
  show()
  const tool = toolOn(), { hand } = desk, on = (tool || hand && top()) && nameOf(desk.sheet.id, top().id)
  // the news of it may be here before the answer is
  if (!desk.sheet && !hand && !tool) desk.looksUp?.(given.idea)
  // most cards begin from what lies on top, and that is what the person sees
  if (tool && desk.stays && given.sheet === desk.sheet.id) await putBack(desk.sheet.id, desk.stays)
  const drawn = await act(name, given), stays = !desk.sheet && !hand && !tool
  desk.sending = false
  if (drawn && stays) {
    sent(given.idea)
  } else if (drawn) {
    if (tool) made(tool, on)
    if (hand) made(`words ${hand}`, on || '')
    desk.unsent = desk.letterOut = desk.connecting = false
    desk.next = desk.hand = ''
    putAway()
    if (drawn.sheet !== desk.sheet?.id) await lift(drawn.sheet)
    followTop()
    // beside the open rulers it stands at the value itself
    if (drawn.brought_because && !desk.turning) desk.trouble = { code: 'brought', say: drawn.brought_because, facts: {}, repairs: [], tried: name }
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
export async function goOn(together = false) {
  const next = desk.next.trim(), card = together ? null : mover(top()) ?? changer()
  if (!next || desk.sending) return
  if (card) return sendOrKeep('draw', { idea: next, card: card.id, sheet: desk.sheet.id, settings: {} })
  // On a wall of drafts nothing is chosen yet: other words mean another direction.
  if (isWall(top())) return sendOrKeep('draw', { ...wanted(), idea: next })
  const before = desk.words.trim().replace(/[。.,，、]$/, ''), dense = /[\u3040-\u30ff\u4e00-\u9fff]/.test(before)
  await sendOrKeep('draw', { ...wanted(), idea: [before, next].filter(Boolean).join(dense ? '，' : ', ') })
}

/** The same words as a picture of their own, in the shape and with the model of this one. */
export function drawNew() {
  const card = desk.cards.find(onlyWords), same = card === desk.card
  return sendOrKeep('draw', { idea: desk.next.trim(), card: card.id, model: same ? desk.model : '', settings: same ? desk.touched : {}, sheet: '' })
}

/** A card with a picture in the hand. What it works on is the picture on top. */
export const drawWith = (card, given) => sendOrKeep('draw', { card: card.id, sheet: desk.sheet?.id ?? '', settings: {}, ...given, idea: given.idea || wordsFor(card) })

const notHere = trouble => ['model_missing', 'model_half_here', 'model_incomplete', 'model_elsewhere'].includes(trouble?.code)

/** While a model is on its way, an idea for it needs no second question. With `told` the button said what has to be fetched first, and one press does both. @type {Served.Ask} */
export async function sendOrKeep(name, given, told = false) {
  const drawn = await send(name, given)
  if (drawn || !notHere(desk.trouble)) return drawn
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

export const waysToChange = async version => (await ask('ways_to_change', { sheet: desk.sheet.id, version: version.id })).result?.ways // eslint-disable-line own/heard -- without them the slip offers one way less

/** What the slip of tracing paper gives back: a drawing over the picture, what should be there, and the model and the denoise if they chose them. */
export async function changePlace(version, { drawing, words, model, denoise, gone }) {
  const sheet = desk.sheet.id, marked = await act('mark_drawn', { sheet, version: version.id, drawing })
  if (marked) await sendOrKeep('draw', { idea: words, card: desk.circle, ...gone && { gone }, ...model && { model }, sheet, settings: { mark: marked.mark, ...denoise && { denoise } } }, true)
}

/** The lamp is held over the picture without lamps, also when a lit one lies on top. */
export async function takeLamp(version, wait) {
  const taken = await act('take_lamp', { sheet: desk.sheet.id, version: version.id, wait })
  if (!taken || !desk.sheet) return null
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
  const sheet = desk.sheet.id, lies = standsOn(top(), desk.light), named = await act('name_light', { lamps })
  if (named) await sendOrKeep('draw', { idea: named.words, card: desk.light, sheet, settings: { picture: version, lamps, ...background !== Boolean(lies.background) && { background } } })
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
  if (begun && given?.idea) await onceFetched(begun, name, given)
  show()
}

/** What should be drawn once the person has said yes to a model that hardly runs here. */
let agreeing = null
const onceFetched = (begun, name, given) => begun.asked ? void (agreeing = { id: begun.asked, name, given }) : keepForLater(name, given)
export async function settled({ id, state, answer }) {
  if (agreeing?.id !== id || !['yes', 'no'].includes(state)) return
  const { name, given } = agreeing
  agreeing = null
  if (state === 'no') return
  if (answer.ok) return keepForLater(name, given)
  desk.trouble = answer.trouble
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
  if (sheet) { rest(sheet); lay(sheet, undefined, true) }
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
    const { model, settings } = repair.with
    return sendOrKeep('draw', { ...repair.with, model: model === top()?.choice && !desk.model ? '' : model, settings: changed(settings) })
  }
  const done = await act(repair.do, repair.with)
  if (!done) return
  if (notHere(trouble) && ['draw', 'take_answer'].includes(trouble.tried)) await onceFetched(done, trouble.tried, trouble.given)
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
