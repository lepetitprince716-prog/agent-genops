import { ask, say } from './hub.js'
import { h } from './signs.js'
import { current, facts, put } from './sheet.js'
import { look, said, takePrompt, writing } from './said.js'

/** One sentence under the slip one writes on, with what can be done about it. */
export const note = h('div', { className: 'ul-note', role: 'status', hidden: true })
const above = h('div', { className: 'underlight-slip', role: 'status' })
above.dataset.letters = ''
const answerField = h('textarea', { rows: 2, spellcheck: false, className: 'ul-answer' })
let told = '', first = null

/** `repairs` are `[label, act]`. An answer of `act` takes the sentence's place. Where there is nothing to write on, it lies at the top of the table. */
export function showSlip(text, repairs) {
  if (told === text) return
  closeSlip()
  told = text
  const line = h('p', {}, text)
  const doing = act => async () => {
    try {
      line.textContent = await act() || line.textContent
    } catch (error) {
      line.textContent = error.message
    }
  }
  const buttons = repairs.map(([label, act]) => h('button', { type: 'button', onclick: doing(act) }, label))
  if (document.documentElement.dataset.underlight && writing()) {
    note.replaceChildren(line, ...buttons)
    note.hidden = false
    lead(repairs.length ? { word: repairs[0][0], act: doing(repairs[0][1]) } : null)
  } else {
    above.replaceChildren(line, ...buttons)
    document.body.append(above)
  }
}

export function closeSlip() {
  told = ''
  note.hidden = true
  above.remove()
  if (first) lead(null)
}

/** The button stands in `go.js` and hears of this through `look`. */
function lead(way) {
  first = way
  look(true)
}

/** What the one button does as long as the sentence stands there: nothing can be drawn before. */
export const wayOut = () => first

/** The letter for an AI that cannot reach the desk goes to the clipboard, and a place for its answer opens. */
export async function copyLetter() {
  const { idea, mark } = said(), { letter } = await ask('write_letter', { idea, card: mark.card, model: mark.choice })
  const copied = await navigator.clipboard.writeText(letter).then(() => true, () => false)
  const own = copied ? null : h('textarea', { rows: 3, readOnly: true, className: 'ul-answer', onfocus() { this.select() } }, letter)
  answerField.value = ''
  answerField.placeholder = answerField.ariaLabel = say('desk.answer')
  note.replaceChildren(note.firstChild, ...(own ? [own] : []), answerField)
  lead({ word: say('editor.paste'), act: paste })
  ;(own ?? answerField).focus()
  return say(copied ? 'desk.copied' : 'desk.copy.by_hand')
}

/** A browser may ask before a page reads the clipboard, or not let it. Then the person pastes themselves. */
async function paste() {
  answerField.value ||= await navigator.clipboard.readText().catch(() => '')
  answerField.value ? await takeAnswer() : answerField.focus()
}

async function takeAnswer() {
  const { mark } = said(), text = answerField.value.trim()
  if (!text) return
  try {
    const { prompt, written_by: by, settings } = await ask('read_answer', { answer: text, card: mark.card })
    if (current() !== mark) return
    takePrompt(prompt, by)
    for (const { id, options } of facts()?.presets ?? []) if (settings[id]) put(options[settings[id]].values)
    closeSlip()
  } catch (error) {
    note.firstChild.textContent = error.message
  }
}
answerField.addEventListener('paste', () => setTimeout(takeAnswer))
answerField.addEventListener('change', takeAnswer)
