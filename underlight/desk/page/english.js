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
export const from = (who, mine, version) => mine || who === HERE && version && noted(version).unread ? say('desk.wrote_yourself') : who === HERE ? say('words.here') : say('desk.wrote', { who })

const LETTERS = /(?!\p{Script=Latin})\p{L}/u, QUOTED = /["“「『《‘«„][^"”」』》’»“]*["”」』》’»“]/g

/** The words are still the person's own, and the model of this version reads only others. */
export function isUnread(version) {
  const model = desk.cards.find(({ id }) => id === version?.card)?.models.find(({ id }) => id === version.choice)
  return Boolean(model?.reads?.length && !version.written_by && !version.wrote && LETTERS.test((version.prompt ?? '').replace(QUOTED, '')))
}

/** The rating Anima wants in front, said in words one knows. */
const RATED = /^safe,\s*/
export const rating = prompt => prompt.includes('\n') ? '' : prompt.match(RATED)?.[0] ?? ''

/** What is to be known about the words of a version: what this computer did not understand, and letters its model cannot write. Asked for once. */
const known = new Map()
const NOTHING = {}
export function noted({ id, prompt = '', written_by }) {
  const key = [desk.sheet.id, id, prompt].join()
  if (written_by !== HERE && !prompt.match(QUOTED)) return NOTHING
  if (!known.has(key)) {
    known.set(key, NOTHING)
    ask('about_words', { sheet: desk.sheet.id, version: id }).then(({ result }) => { if (result && Object.keys(result).length) { known.set(key, result); show() } })
  }
  return known.get(key)
}
export const notedKey = version => version && JSON.stringify(noted(version))

export function under(version, who, mine) {
  if (!version || who !== HERE || mine) return null
  const { unread, unsure, guessed } = noted(version)
  const line = unread ? say('words.unread') : unsure ? say('words.unsure', { words: unsure.join(say('words.between')) }) : guessed && say('words.guessed')
  const said = [line && h('span', { class: 'quiet' }, line),
    (isFirst(version) || unread) && act('plug', say('words.better'), { onclick: () => { Object.assign(desk, { connecting: true, letterOut: false, turning: false, open: '' }); show() } })].filter(Boolean)
  return said.length > 0 && h('div', { class: 'beneath' }, ...said)
}
