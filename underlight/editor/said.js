import { app } from '/scripts/app.js'
import { facts, widget } from './sheet.js'
import './underlight.js'
import { front, markOf, sheets, standing } from './table.js'

/** The sheet one writes on. None while one is inside a sheet, or in a file of somebody else. */
export function writing() {
  if (!markOf(front()) || app.canvas.graph !== front()) return null
  return sheets().find(({ node, role }) => role === 'writes' && boxOf(node)) ?? null
}

const boxOf = node => {
  const bound = widget('prompt')
  return bound?.node === node ? bound.widget : node.widgets?.find(({ type }) => type === 'customtext')
}

/** The sheet of a card that needs no words, such as one for light. Its button and what went wrong stand with its values. */
export const wordless = () => said() || !markOf(front()) || app.canvas.graph !== front() ? null : withNumbers()
function withNumbers() {
  const all = sheets().filter(({ role }) => role === 'numbers')
  return all.find(({ node }) => node.subgraph) ?? all[0] ?? null
}

/** The person's sentence and the text for the model. As long as nobody wrote a prompt, the sentence stands in it.
 *  `older` is a prompt that no longer fits the sentence, `wrote` the prompt before the person changed words in it. */
export function said() {
  const sheet = writing()
  if (!sheet) return null
  const mark = markOf(front()), box = boxOf(sheet.node), prompt = String(box.value ?? '')
  return { ...sheet, mark, box, prompt, idea: mark.idea ?? prompt, older: mark.older ?? null, wrote: mark.wrote ?? '', by: mark.written_by ?? '' }
}

/** Give a control of ComfyUI's another value, as a hand would. */
export function turn(its, value) {
  if (its.value === value) return
  its.value = value
  its.callback?.(value)
}

/** What the person did until now becomes one step of undo. */
export const step = () => app.extensionManager.workflow?.activeWorkflow?.changeTracker?.captureCanvasState?.()

/** The file keeps the prompt its notes speak of, so that a prompt written past them is known for one. */
function put({ mark, box }, prompt) {
  mark.prompt = prompt
  turn(box, prompt)
}

let around = null

/** What stands before and after the sentence in the prompt, such as "safe, ". Null when the prompt says it in other words. */
function framed({ idea, prompt, by }) {
  if (!idea.trim() || !prompt.trim()) return around ?? [facts()?.lead ?? '', '']
  if (by) return null
  const sentence = idea.trim(), known = [around, [facts()?.lead ?? '', '']].find(each => each && prompt.trim() === (each[0] + sentence + each[1]).trim())
  if (known) return known
  // "a" stands in "safe" too, so only whole words count
  for (let at = prompt.indexOf(sentence); at >= 0; at = prompt.indexOf(sentence, at + 1)) {
    const frame = [prompt.slice(0, at), prompt.slice(at + sentence.length)]
    if (!/[\p{L}\p{N}]$/u.test(frame[0]) && !/^[\p{L}\p{N}]/u.test(frame[1])) return frame
  }
  return null
}

export function writeIdea(idea) {
  const now = said()
  if (!now || idea === now.idea) return
  const { mark } = now, frame = framed(now)
  mark.idea = idea
  if (!frame && !mark.older) mark.older = { idea: now.idea, prompt: now.prompt, by: now.by, wrote: now.wrote }
  if (mark.older?.idea.trim() === idea.trim()) return useOlder()
  around = frame ?? [facts()?.lead ?? '', '']
  Object.assign(mark, { written_by: '', wrote: '' })
  put(now, idea.trim() ? around[0] + idea.trim() + around[1] : '')
  look()
}

/** The prompt that was struck out counts again, for the sentence as it is now. */
export function useOlder() {
  const now = said(), older = now?.older
  if (!older) return
  Object.assign(now.mark, { older: null, written_by: older.by, wrote: older.wrote })
  put(now, older.prompt)
  look()
}

export function writePrompt(text) {
  const now = said()
  if (!now || text === now.prompt) return
  now.mark.wrote ||= now.prompt
  if (now.mark.wrote === text) now.mark.wrote = ''
  put(now, text)
  look()
}

/** The prompt somebody else wrote for the sentence, such as an AI in another window. */
export function takePrompt(prompt, by) {
  const now = said()
  Object.assign(now.mark, { older: null, written_by: by, wrote: '' })
  put(now, prompt)
  look()
}

const acts = new Set()
let last = '', beat = 0

/** `act(said)` is called whenever something on the sheet one writes on has changed, whoever changed it: a hand, an AI, undo or ComfyUI. */
export function heed(act) {
  acts.add(act)
  act(said())
  return () => acts.delete(act)
}

/** ComfyUI says nothing when a script or an AI turns a value, so the sheet is read a few times a second. It is a handful of values. */
export function look(anew = false) {
  const now = said()
  const all = now ? JSON.stringify([now.mark, now.prompt, facts()?.version, now.node.widgets.map(({ value, type }) => type === 'underlight' ? 0 : value)]) : ''
  if (all === last && anew !== true) return
  last = all
  if (now) before = { ...now, card: now.mark.card, sheet: now.mark.sheet, version: now.mark.version, choice: now.mark.choice, own: Boolean(framed(now)) }
  for (const act of acts) {
    try {
      act(now)
    } catch (error) {
      console.error('Underlight', error)
    }
  }
}

/** The sheet was laid for another kind of picture: what was written goes along, with what this kind puts before a sentence. */
let before = null
function carry() {
  const now = said(), laid = facts()
  if (now && laid && now.mark.idea === undefined) {
    const { lead = '' } = laid
    now.mark.idea = laid.document.extra.underlight.idea ?? (now.prompt.startsWith(lead) ? now.prompt.slice(lead.length) : now.prompt)
  }
  if (now && before && now.mark.card === before.card && now.mark.sheet === before.sheet && now.mark.version === before.version && now.mark.choice !== before.choice) {
    const { idea, by, wrote, older, own, prompt } = before
    Object.assign(now.mark, { idea, written_by: by, wrote, older })
    put(now, own && idea.trim() ? (laid?.lead ?? '') + idea.trim() : prompt)
  }
  before = null
}

const soon = () => beat && setTimeout(look)
for (const event of ['input', 'change', 'click', 'keyup']) document.addEventListener(event, soon, true)

standing((sheets, why) => {
  if (why === 'open') {
    around = null
    carry()
  }
  clearInterval(beat)
  beat = why === 'left' ? 0 : setInterval(look, 300)
  look(true)
})
