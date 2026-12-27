import { hear, say } from '../server.js'
import { act } from '../actions.js'
import { desk, show, view } from '../state.js'

/** What the page asks of the person's own AI: one press, and the words come back to the place where they belong. */
const BESIDE = /\bClaude\//.test(navigator.userAgent) ? 'claude' : ''
const NOBODY = { way: 'letter', who: '', far: false }
export const near = () => desk.offers.has('ask_ai') ? desk.guest.near ?? NOBODY : null

let asked = false
async function learnNear() {
  asked = true
  const told = desk.offers.has('near_ai') && await act('near_ai', { beside: BESIDE, sheet: desk.sheet?.id ?? '' })
  if (told && JSON.stringify(told) !== JSON.stringify(desk.guest.near)) { desk.guest = { ...desk.guest, near: told }; show() }
}
addEventListener('focus', () => { if (desk.opened) learnNear() })
let heard
view(() => {
  if (!desk.opened) return
  const now = `${desk.guest.busy} ${desk.guest.listens}`
  if (!asked || heard !== now) { heard = now; learnNear() }
})

/** What only this page knows of a request: how it went out, and with what. */
const sentOut = new Map()
export const outOf = ask => sentOut.get(ask.id) ?? {}
const note = (id, more) => sentOut.set(id, { ...sentOut.get(id), ...more })
const lies = ({ state, version, kind }) => ['waiting', 'taken'].includes(state) || state === 'done' && !version && kind === 'imagine'
export const asksOf = kind => Object.values(desk.asks ?? {}).filter(ask => ask.kind === kind && lies(ask))

const NOBODY_AFTER = 15000, SLOW_AFTER = 60000, SOON = 200
const since = (at, id) => Date.now() - Math.max(Date.parse(at) || 0, outOf({ id }).waitsSince ?? 0)
const ends = new Set()
function keep(ask) {
  desk.asks = { ...desk.asks, [ask.id]: ask }
  // the page looks again when somebody should have come
  for (const [state, at, after] of [['waiting', ask.made_at, NOBODY_AFTER], ['taken', ask.taken_at, SLOW_AFTER]]) if (ask.state === state) setTimeout(show, Math.max(0, after - since(at, ask.id)) + SOON)
  if (ask.state === 'done') for (const end of ends) end(ask)
  show()
}
hear('ask', ({ ask }) => keep(ask))
/** `end(ask)` once an answer came. */
export const whenDone = end => ends.add(end)
export function forget({ id }) { const { [id]: gone, ...rest } = desk.asks; desk.asks = rest; show() }

async function copy(text, ask) {
  try { await navigator.clipboard.writeText(text); note(ask.id, { text: '' }) } catch { note(ask.id, { text }) }
}

/** One press. Where a chat listens it goes out at once, else the program is opened with a line in it, else a letter is copied for any AI. */
let underway = false
export async function askAi(kind, given = {}) {
  if (underway) return null // a second press while the first is on its way would ask, and cost, twice
  underway = true
  try { return await askOnce(kind, given) } finally { underway = false }
}

async function askOnce(kind, given) {
  const told = near().far ? await byLetter(kind, given) : await act('ask_ai', { kind, beside: BESIDE, ...given })
  if (!told) return null
  note(told.ask.id, { given, reached: told.way, who: near().who, waitsSince: Date.now() })
  if (told.way === 'letter') await copy(told.letter, told.ask)
  // a chat that listens is quicker than the answer: what the event said since counts
  keep(desk.asks?.[told.ask.id] ?? told.ask)
  if (told.way === 'program') {
    const opened = await act('open_ai', { ask: told.ask.id })
    if (opened && !opened.sent && !opened.opened) await copy(opened.line, told.ask)
    note(told.ask.id, { reached: opened?.sent ? 'sent' : opened?.opened ? 'opened' : 'line', waitsSince: Date.now() })
    show()
  }
  return desk.asks[told.ask.id] ?? told.ask
}
/** A page on another device cannot reach the program, so there the letter is all there is. */
async function byLetter(kind, given) {
  const written = await act('write_letter', { kind, ...given })
  return written && { way: 'letter', letter: written.letter, ask: { id: `here-${Date.now()}`, kind, sheet: given.sheet ?? '', idea: given.idea ?? '', state: 'waiting', who: '', made_at: new Date().toISOString(), here: true } }
}

export async function withdraw(ask) {
  forget(ask)
  if (!ask.here && ask.state !== 'done') await act('withdraw_ask', { id: ask.id })
}
export async function copyAgain(ask) {
  const { given = {} } = outOf(ask), written = await act('write_letter', { kind: ask.kind, idea: ask.idea, sheet: ask.sheet, ...given, ...!ask.here && { ask: ask.id } })
  if (!written) return
  await copy(written.letter, ask)
  note(ask.id, { reached: 'letter' })
  show()
}
export async function answer(ask, words) {
  const { given = {} } = outOf(ask), { number, ...rest } = given
  const done = words.trim() && await act('take_answer', { kind: ask.kind, idea: ask.idea, sheet: ask.sheet, ...rest, answer: words, ...!ask.here && { ask: ask.id } })
  if (done && ask.here) { forget(ask); if (ask.kind === 'tune') for (const end of ends) end({ ...ask, state: 'done', sheet: done.sheet, version: done.version, who: done.written_by, why: done.why }) }
  return done
}
export const waitOn = ask => { note(ask.id, { waitsSince: Date.now() }); keep(ask) }

/** What stands beside a request while it is on its way, and what can be done then: names of acts. */
export function stage(ask) {
  const { reached = near()?.way === 'letter' ? 'letter' : '', text, who: meant } = outOf(ask), who = ask.who || meant || desk.guest.near?.who || say('desk.my_ai')
  if (reached === 'letter' && ask.state === 'waiting') return { says: say('desk.ask.letter_copied'), paste: true, text, acts: ['copy_again', 'never_mind'] }
  if (ask.state === 'done') return { says: say('desk.ask.nothing_came', { who }), acts: ['copy', 'never_mind'] }
  if (ask.state === 'taken') return since(ask.taken_at, ask.id) > SLOW_AFTER ? { says: say('desk.ask.slow', { who }), acts: ['wait_on', 'copy', 'stop'] } : { says: say(`desk.ask.taken.${ask.kind}`, { who }), busy: true, acts: ['stop'] }
  if (near()?.busy && near().way === 'listens') return { says: say('desk.ask.after', { who: near().who }), acts: ['copy', 'never_mind'] }
  if (since(ask.made_at, ask.id) > NOBODY_AFTER) return { says: say('desk.ask.nobody'), acts: ['copy', 'never_mind'] }
  if (reached === 'sent') return { says: say('desk.ask.sent', { who }), acts: ['copy', 'never_mind'] }
  if (reached === 'opened') return { says: say('desk.ask.opened', { who }), acts: ['copy', 'never_mind'] }
  if (reached === 'line') return { says: say('desk.ask.line_copied', { who }), text, acts: ['copy', 'never_mind'] }
  return { says: say(`desk.ask.taken.${ask.kind}`, { who }), busy: true, acts: ['never_mind'] }
}
export const stageKey = kind => [near(), ...asksOf(kind).map(ask => [ask.id, stage(ask)])]
