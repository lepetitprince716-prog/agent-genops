import { $, settle } from './dom.js'
import { ask, told } from './server.js'
import { desk, followTop, model, nameOf, rest, show, top } from './state.js'

export async function act(name, given = {}) {
  const answer = await ask(name, given)
  if (answer.ok) desk.trouble = null
  else if (answer.closed) desk.closed = true
  else desk.trouble = { ...answer.trouble, tried: name, given }
  show()
  return answer.ok ? answer.result : null
}

export function lay(sheet) {
  const arrives = sheet?.id !== desk.sheet?.id || sheet?.versions.length !== desk.sheet?.versions.length
  const change = () => {
    desk.sheet = sheet
    followTop()
    history.replaceState(null, '', sheet ? `#${sheet.id}` : location.pathname + location.search)
    show()
  }
  arrives ? settle(async () => { change(); await null }) : change()
}

export async function lift(id) {
  desk.unsent = desk.letterOut = false
  const sheet = await act('read_sheet', { sheet: id })
  if (sheet) lay(sheet)
}

export function newSheet() {
  desk.unsent = desk.letterOut = false
  desk.trouble = null
  lay(null)
  document.querySelector('#words')?.focus()
}

const wanted = () => ({ idea: desk.words.trim(), card: desk.card.id, model: desk.model, settings: desk.touched, sheet: desk.sheet?.id ?? '' })

async function send(name, given) {
  desk.sending = true
  show()
  const drawn = await act(name, given)
  desk.sending = false
  if (drawn) {
    desk.unsent = desk.letterOut = false
    if (drawn.sheet !== desk.sheet?.id) await lift(drawn.sheet)
    followTop()
    $('table').scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
  }
  show()
  return drawn
}

export async function draw() {
  if (!desk.words.trim() || desk.sending) return
  await sendOrKeep('draw', wanted())
}

/** While a model is on its way, an idea for it needs no second question. */
async function sendOrKeep(name, given) {
  if (await send(name, given) || desk.trouble?.code !== 'model_missing') return
  if (Object.values(desk.tasks).some(task => task.state === 'running')) await keepForLater(name, given)
}

export const again = () => { desk.unsent = false; followTop(); return send('draw', wanted()) }

export const redraw = () => { desk.unsent = false; followTop(); return send('draw', { ...wanted(), exactly: true }) }

export const answered = answer => sendOrKeep('take_answer', { ...wanted(), answer, written_for: model() })

export async function copyLetter() {
  const written = await letter()
  if (!written) return
  desk.letterText = null
  try {
    await navigator.clipboard.writeText(written.letter)
  } catch {
    desk.letterText = written.letter
  }
  desk.letterOut = true
  show()
  $('answer')?.focus()
}

const letter = () => act('write_letter', { idea: desk.words.trim(), card: desk.card.id, model: model() })

async function keepForLater(name, given) {
  const kept = await act('draw_when_ready', { do: name, given })
  if (kept) { desk.waiting = kept.waiting; desk.unsent = desk.letterOut = false }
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

/** Do what a trouble offers. What failed because a model was missing is drawn once the model is there. */
export async function repair(trouble, repair, openDrawer) {
  if (repair.do === 'check_computer') return openDrawer('computer')
  if (repair.do === 'write_letter') { desk.trouble = null; return copyLetter() }
  if (repair.do === 'make') {
    desk.model = repair.with.model
    desk.unsent = true
    return sendOrKeep('draw', repair.with)
  }
  const done = await act(repair.do, repair.with)
  if (!done) return
  if (trouble.code === 'model_missing' && trouble.tried) await keepForLater(trouble.tried, trouble.given)
}

export async function reply(question, yes) {
  desk.questions = desk.questions.filter(other => other.id !== question.id)
  show()
  await act('answer_request', { id: question.id, yes })
}

export async function choose(chosen) {
  Object.assign(desk, chosen)
  show()
  await act('choose', chosen)
}

export const progressOf = version => desk.progress[nameOf(desk.sheet.id, version.id)]
export { told, top }
