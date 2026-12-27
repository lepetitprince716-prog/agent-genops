import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, show } from '../state.js'
import { act as ask } from '../actions.js'
import { set } from '../dials.js'
import { act } from '../sign.js'
import { newest } from '../feed/feed.js'
import { asksOf, whenDone } from '../asking/asking.js'
import { aiAct, onItsWay } from '../asking/shows.js'

/** Values an AI sets go by the newest press; what it turned lies on the slip, with its reason and the way back. */
const NOT_VALUES = ['prompt', 'idea', 'seed']
whenDone(done => {
  if (done.kind !== 'tune') return
  const version = desk.heard[done.sheet]?.versions.find(({ id }) => id === done.version), turned = Object.entries(version?.turned ?? {}).filter(([name]) => !NOT_VALUES.includes(name))
  if (!turned.length) return
  const before = { touched: desk.touched, model: desk.model }, { model = desk.model, ...values } = Object.fromEntries(turned.map(([name, { to }]) => [name, to]))
  set(values, model === desk.card.model ? '' : model)
  desk.tuned = { who: done.who, why: done.why, names: turned.map(([name]) => name), before, sheet: done.sheet }
  show()
})
function undo() {
  const { before, names, sheet } = desk.tuned
  Object.assign(desk, { ...before, tuned: null })
  show()
  ask('give_back', { sheet, settings: names })
}
export const tunedKey = () => desk.tuned && [desk.tuned.why, desk.tuned.names]
export function tuning() {
  const [on] = asksOf('tune')
  if (on) return h('div', { class: 'menu-asks' }, ...onItsWay(on))
  return desk.tuned && h('p', { class: 'menu-why' }, h('span', {}, say('desk.ask.why', { who: desk.tuned.who, why: desk.tuned.why })), act('undo', say('menus.undo'), { onclick: undo }))
}
export const tuneAct = () => newest() && !asksOf('tune').length && aiAct('tune', 'tune', () => ({ sheet: newest().sheet, idea: desk.words.trim() || newest().idea }))
