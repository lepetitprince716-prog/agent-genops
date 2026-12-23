import { h } from '../dom.js'
import { say } from '../server.js'
import { ruler as oneRuler } from '../knobs/ruler.js'

let worn = false
export function styled() {
  if (!worn) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('finish.css', import.meta.url).href }))
  worn = true
}

/** The models that can do it, as choices circled by hand. */
export const ways = (known, now, choose) => known.length > 1 && h('div', { class: 'several', role: 'group', 'aria-label': say('cards.dial.model') }, ...known.map(({ id, name }) =>
  h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(id === now?.id), onclick: () => choose(id) }, name)))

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

/** What it costs before it begins: a download, or the seconds this computer needs. Nothing is said about one that never ran it. */
export function takes(way, times = 1) {
  if (!way) return ''
  if (way.fetch) return say('circle.way.fetch', { size: way.fetch })
  const seconds = way.seconds * times
  return seconds ? say(seconds < 90 ? 'parts.seconds' : 'parts.minutes', { count: seconds < 90 ? Math.max(1, Math.round(seconds)) : Math.round(seconds / 60) }) : ''
}

export const button = (words, go, off) => h('button', { type: 'button', class: 'key', disabled: off, onclick: event => { event.currentTarget.disabled = true; go() } }, words)
