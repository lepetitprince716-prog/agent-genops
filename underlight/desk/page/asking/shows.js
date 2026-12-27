import { h } from '../dom.js'
import { say } from '../server.js'
import { act } from '../sign.js'
import { answer, askAi, asksOf, copyAgain, near, stage, waitOn, withdraw } from './asking.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('asking.css', import.meta.url).href }))

const WORD = { imagine: 'desk.ask.imagine', again: 'desk.ask.again', tune: 'desk.ask.tune', mend: 'desk.ask.mend' }
/** The words on a press for the AI, with the name of the one that would answer. Nobody there: the same press copies a letter for any of them. */
export const wordFor = what => near().way === 'letter' ? say('desk.ask.copy') : say(WORD[what], { who: near().who })
export const signFor = () => near().way === 'letter' ? 'copy' : 'pen'
/** A quiet press for the AI, or nothing where the desk cannot ask. */
export const aiAct = (what, kind, given, then) => near() && act(signFor(), wordFor(what), { class: 'asks-ai', onclick: async () => { const ask = await askAi(kind, given()); if (ask) then?.(ask) } })

const DOES = { copy: copyAgain, copy_again: copyAgain, never_mind: withdraw, stop: withdraw, wait_on: waitOn }
const SIGNS = { copy: 'copy', copy_again: 'copy', never_mind: 'close', stop: 'close', wait_on: 'again' }

/** Under the person's words: who writes, or what to do so that somebody does, and a place for an answer that is brought by hand. */
export function onItsWay(ask, ...more) {
  const { says, busy, paste, text, acts } = stage(ask)
  const go = h('button', { type: 'button', class: 'key asks-go', hidden: true, onclick: () => give() }, say('desk.ask.take'))
  const field = paste && h('textarea', { rows: 2, class: 'asks-paste', placeholder: say('desk.ask.paste_here'), 'aria-label': say('desk.ask.paste_here'), oninput: () => { go.hidden = !field.value.trim() }, onpaste: () => setTimeout(() => give()) })
  const give = async () => { go.disabled = true; if (!await answer(ask, field.value)) go.disabled = false }
  return [
    h('p', { class: `asks-says ${busy ? 'busy' : ''}`, role: 'status' }, says),
    text && h('textarea', { class: 'asks-letter', readOnly: true, rows: 3, 'aria-label': says, onfocus: event => event.target.select() }, text),
    field && h('div', { class: 'asks-answer' }, field, go),
    h('div', { class: 'acts' }, ...more, ...acts.map(name => act(SIGNS[name], say(`desk.ask.${name}`), { onclick: () => DOES[name](ask) })))
  ]
}

/** Beside the repairs of a trouble. */
export const mends = () => {
  const [ask] = asksOf('mend')
  return ask ? h('div', { class: 'asks-mend' }, ...onItsWay(ask)) : near() && h('div', { class: 'choices' }, aiAct('mend', 'mend', () => ({})))
}

/** On the slip: the large key where a chat listens, a second one beside the plain key elsewhere. */
export const aiKey = (go, off) => near() && h('button', { type: 'button', class: `key asks-key ${near().way === 'listens' ? '' : 'second'}`, disabled: off, onclick: go }, h('span', {}, wordFor('imagine')))
