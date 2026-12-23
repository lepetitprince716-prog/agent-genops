import { h } from './pencil.js'
import { writing } from './said.js'

/** One sentence under the slip one writes on, with what can be done about it. */
export const note = h('div', { className: 'ul-note', role: 'status', hidden: true })
const above = h('div', { className: 'underlight-slip', role: 'status' })
let said = ''

/** `repairs` are `[label, act]`. An answer of `act` takes the sentence's place. Where there is nothing to write on, it lies at the top of the table. */
export function showSlip(text, repairs) {
  if (said === text) return
  closeSlip()
  said = text
  const line = h('p', {}, text)
  const buttons = repairs.map(([label, act]) => h('button', { type: 'button', async onclick() {
    try {
      line.textContent = await act() || line.textContent
    } catch (error) {
      line.textContent = error.message
    }
  } }, label))
  if (document.documentElement.dataset.underlight && writing()) {
    note.replaceChildren(line, ...buttons)
    note.hidden = false
  } else {
    above.replaceChildren(line, ...buttons)
    document.body.append(above)
  }
}

export function closeSlip() {
  said = ''
  note.hidden = true
  above.remove()
}
