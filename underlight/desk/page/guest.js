import { h } from './dom.js'
import { ask, hear, say } from './server.js'
import { desk, nameOf, pictureAt, show, view } from './state.js'
import { reply } from './actions.js'
import { act } from './sign.js'
import { inHand } from './hand.js'

/** The AI at the table: which one, what it does now, and what it asks. */
let programs = null

async function meet() {
  programs = []
  const answer = await ask('list_ai') // eslint-disable-line own/heard -- the place at the table stays empty, as before any AI came
  if (answer.ok) { programs = answer.result.programs; show() }
}

export const meetAgain = () => { programs = null; show() }
view(() => { if (desk.opened && !desk.firstStart && !programs && desk.offers.has('list_ai')) meet() })
hear('at_work', ({ who, doing, listens = '', busy = false }) => { desk.guest = { ...desk.guest, who: who || desk.guest.who, doing, listens, busy, came: true }; show() })

export const others = () => programs ?? []
export const isHere = () => Boolean(desk.guest.doing || desk.guest.came) || others().some(program => program.connected)

/** One line for the bar. */
export function guest() {
  const who = desk.guest.who || desk.guest.near?.who || others().find(program => program.connected)?.name || say('desk.my_ai')
  if (desk.guest.doing && !desk.closed) return say('desk.does', { who, doing: desk.guest.doing })
  return isHere() ? say('desk.connected', { who }) : say('desk.connect')
}

/** With a tool in the hand a question waits in the bar until it is looked at: laid on the table it would push the picture away under the hand. */
const waits = asked => inHand() && desk.looksAt !== asked.id
export const waiting = () => desk.questions.find(waits) ?? null
export const question = () => desk.questions.find(asked => asked.choices && !waits(asked)) ?? null
export const doubts = () => desk.questions.filter(asked => !asked.choices && !waits(asked))
export const asks = asked => say('desk.does', { who: asked.who || desk.guest.who || say('desk.my_ai'), doing: { text: 'hub.doing.ask_person' } })
export function lookAtQuestion({ id }) {
  desk.looksAt = id
  show()
}

const pictureOf = ({ sheet, version }) => {
  const paper = desk.heard[sheet] ?? (desk.sheet?.id === sheet ? desk.sheet : null), drawn = paper?.versions.find(other => other.id === version)
  return !drawn || drawn.state === 'done' ? { file: drawn?.picture ?? '' } : null
}

export const questionKey = asked => asked && [asked.id, asked.question, asked.who, asked.choices.map(choice => [choice, pictureOf(choice)])]

/** What it asks, with a picture for each answer. One touch answers; so does what somebody writes below. */
export function askedBy(asked) {
  const pictured = asked.choices.some(choice => choice.sheet)
  return [
    h('div', { class: 'who' }, h('b', {}, asked.who || desk.guest.who || say('desk.my_ai')), act('back', say('desk.never_mind'), { onclick: () => reply(asked, { yes: false }) })),
    h('p', { class: 'ask' }, asked.question),
    h('div', { class: `answers ${pictured ? 'pictured' : ''}`, style: `--n:${asked.choices.length}` }, ...asked.choices.map((choice, place) => h('button', { type: 'button', class: pictured ? 'answer' : 'key', onclick: () => reply(asked, { choice: place + 1 }) },
      pictured && h('span', { class: 'shown' }, choice.sheet && pictureOf(choice) && h('img', { src: pictureAt(nameOf(choice.sheet, choice.version), pictureOf(choice).file, 480), alt: '', onload: ({ target }) => { target.parentElement.style.aspectRatio = target.naturalWidth / target.naturalHeight }, onerror: event => event.target.remove() })), h('span', {}, choice.words || String(place + 1)))))
  ]
}
