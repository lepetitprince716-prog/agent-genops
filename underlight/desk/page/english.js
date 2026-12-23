import { h } from './dom.js'
import { say } from './server.js'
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

export const better = (version, who, mine) => version && who === HERE && !mine && isFirst(version) &&
  h('div', { class: 'better' }, act('plug', say('words.better'), { onclick: () => { Object.assign(desk, { connecting: true, letterOut: false, turning: false, open: '' }); show() } }))
