import { h } from '../dom.js'
import { say } from '../server.js'
import { choice } from '../tool/tool.js'
import { named } from '../names.js'
import { ruler as oneRuler } from '../knobs/ruler.js'

let worn = false
export function styled() {
  if (!worn) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('finish.css', import.meta.url).href }))
  worn = true
}

/** The models that can do it, as choices circled by hand. */
export const ways = (known, now, choose, yours) => known.length > 1 && h('div', { class: 'several', role: 'group', 'aria-label': say('cards.dial.model') }, ...known.map(({ id, name, good_for }) =>
  choice(named(name, good_for), { chosen: id === now?.id, yours, onclick: () => choose(id) })))

/** The one number that says how much changes with this model: a setting of the card, or a dial of the model. */
export function strengthOf(card, way) {
  const setting = card.settings.find(({ kind, only_for }) => kind === 'number' && only_for?.includes(way?.id))
  if (setting) return { ...setting, tested: setting.default, ends: ['parts.soft', 'parts.sharp'] }
  const dial = way?.dials.find(({ id }) => id === 'denoise')
  return dial && { ...dial, ends: ['parts.keeps', 'parts.new'] }
}

/** One number on the desk's own ruler. `set` hears every move, `null` for the tested value; `done` when the hand lets go. */
export function ruler(dial, held, set, done) {
  const one = oneRuler({ knob: { ...dial, ends: dial.ends?.map(end => say(end)) }, say, letGo: done, turned(value) { const free = value === dial.tested; set(free ? null : value); one.set({ value, held: !free }) } })
  one.set({ value: held ?? dial.tested, held: held !== null })
  return h('div', { class: 'half' }, one.element)
}

/** The seconds this computer needs. Nothing is said about one that never ran it. */
export function takes(way, times = 1) {
  if (!way || way.fetch) return ''
  const seconds = way.seconds * times
  return seconds ? say(seconds < 90 ? 'parts.seconds' : 'parts.minutes', { count: seconds < 90 ? Math.max(1, Math.round(seconds)) : Math.round(seconds / 60) }) : ''
}

/** `way` is the model it begins with: what has to be fetched before stands on the button too. */
export const button = (words, go, off, way) => h('button', { type: 'button', class: 'key', disabled: off, onclick: event => { event.currentTarget.disabled = true; go() } }, h('span', {}, words), h('small', {}, way?.fetch ? say('desk.get_first', { size: way.fetch }) : ''))
