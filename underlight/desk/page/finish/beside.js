import { h } from '../dom.js'
import { say } from '../server.js'

let worn = false
export function styled() {
  if (!worn) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('finish.css', import.meta.url).href }))
  worn = true
}

/** The models that can do it, as choices circled by hand. */
export const ways = (known, now, choose) => known.length > 1 && h('div', { class: 'several', role: 'group', 'aria-label': say('cards.dial.model') }, ...known.map(({ id, name }) =>
  h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(id === now?.id), onclick: () => choose(id) }, name)))

/** One number on the desk's own ruler. `set` hears every move, `done` when the hand lets go. */
export function ruler(dial, held, set, ends, done) {
  const now = held ?? dial.tested, facts = value => JSON.stringify({ low: dial.low, high: dial.high, now: value, tested: dial.tested, ticks: Math.round((dial.high - dial.low) / dial.step) })
  const written = value => String(Number(value.toFixed(2)))
  const number = h('input', { type: 'number', class: 'number', 'aria-label': dial.name, min: String(dial.low), max: String(dial.high), step: String(dial.step), value: written(now), onchange: event => {
    const value = event.target.valueAsNumber
    if (Number.isFinite(value)) set(Math.min(dial.high, Math.max(dial.low, Math.round(value / dial.step) * dial.step)))
    done()
  } })
  const drawn = h('div', { class: 'ruler', 'data-pen': 'ruler', 'data-facts': facts(now) }, h('input', { type: 'range', 'aria-label': dial.name, min: String(dial.low), max: String(dial.high), step: String(dial.step), value: String(now),
    oninput: event => { const value = Number(event.target.value); set(value); number.value = written(value); drawn.dataset.facts = facts(value) }, onchange: done, ondblclick: () => { set(null); done() } }))
  return h('div', { class: `dial ${held !== null ? 'yours' : ''} ${ends ? 'with-ends' : ''}`, role: 'group', 'aria-label': dial.name }, h('p', {}, h('span', {}, dial.name), number), drawn, ends && h('p', { class: 'ends quiet' }, ...ends.map(end => h('span', {}, end))))
}

/** What it costs before it begins: a download, or the seconds this computer needs. Nothing is said about one that never ran it. */
export function takes(way, times = 1) {
  if (!way) return ''
  if (way.fetch) return say('circle.way.fetch', { size: way.fetch })
  const seconds = way.seconds * times
  return seconds ? say(seconds < 90 ? 'parts.seconds' : 'parts.minutes', { count: seconds < 90 ? Math.max(1, Math.round(seconds)) : Math.round(seconds / 60) }) : ''
}

export const button = (words, go, off) => h('button', { type: 'button', class: 'key', disabled: off, onclick: event => { event.currentTarget.disabled = true; go() } }, words)
