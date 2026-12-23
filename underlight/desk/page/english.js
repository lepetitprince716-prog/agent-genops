import { h } from './dom.js'
import { ask, say } from './server.js'
import { desk, nameOf, show } from './state.js'
import { act } from './sign.js'

/** In the place where an AI has its name: the computer put the sentence into English itself. */
export const HERE = 'this computer'

const ONCE = 'underlight-better'

/** That an AI writes better is said under the first such words and never again. */
function isFirst(version) {
  const name = nameOf(desk.sheet.id, version.id), told = localStorage.getItem(ONCE)
  if (!told) localStorage.setItem(ONCE, name)
  return !told || told === name
}

/** Whose the words for the model are. */
export const from = (who, mine) => mine ? say('desk.wrote_yourself') : who === HERE ? say('words.here') : say('desk.wrote', { who })

const LETTERS = /[\u1100-\u11ff\u3040-\u30ff\u3130-\u318f\u3400-\u9fff\uac00-\ud7af]/, QUOTED = /["“「『《‘][^"”」』》’]*["”」』》’]/g

/** The words are still the person's own, and the model of this version reads only others. */
export function isUnread(version) {
  const model = desk.cards.find(({ id }) => id === version?.card)?.models.find(({ id }) => id === version.choice)
  return Boolean(model?.reads?.length && !version.written_by && !version.wrote && LETTERS.test((version.prompt ?? '').replace(QUOTED, '')))
}

/** The rating Anima wants in front, said in words one knows. */
const RATED = /^safe,\s*/
export const rating = prompt => prompt.includes('\n') ? '' : prompt.match(RATED)?.[0] ?? ''

/** The words of a sentence this computer may have got wrong. Asked for once. */
const doubts = new Map()
function doubted({ idea }) {
  if (!doubts.has(idea)) {
    doubts.set(idea, [])
    ask('unsure_words', { sentence: idea }).then(({ result }) => { if (result?.words.length) { doubts.set(idea, result.words); show() } })
  }
  return doubts.get(idea)
}
export const doubtKey = (version, who) => who === HERE && doubted(version).join()

export function under(version, who, mine) {
  if (!version || who !== HERE || mine) return null
  const words = doubted(version)
  const said = [words.length > 0 && h('span', { class: 'quiet' }, say('words.unsure', { words: words.join(say('words.between')) })),
    isFirst(version) && act('plug', say('words.better'), { onclick: () => { Object.assign(desk, { connecting: true, letterOut: false, turning: false, open: '' }); show() } })].filter(Boolean)
  return said.length > 0 && h('div', { class: 'beneath' }, ...said)
}
