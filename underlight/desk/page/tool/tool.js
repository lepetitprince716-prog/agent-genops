import { h } from '../dom.js'
import { act } from '../sign.js'
import { penned } from '../pens.js'

const css = new URL('tool.css', import.meta.url).href

/** The first line of a tool: the name of its card as it stands on the envelope, and the one way out. What stands between them belongs to the tool. */
export const heading = (name, away, say, ...between) => h('div', { class: 'top' }, h('h2', {}, name), h('div', { class: 'acts' }, ...between, act('back', say('desk.never_mind'), { class: 'away', onclick: away })))

/** One of several. A ring lies round what is chosen, and its name on yellow once the person chose it. */
export const choice = (words, { chosen = false, yours = false, ...given }, ...before) => h('button', { type: 'button', 'data-pen': 'ring', 'aria-pressed': String(chosen), ...given, class: `opt ${yours ? 'yours' : ''} ${given.class ?? ''}`.replace(/ +/g, ' ').trim() }, ...before, ...Array.isArray(words) ? words : [h('span', {}, words)])

/** A tool with a root of its own takes the look in with this link, and its rings with `penned`. */
export const look = `<link rel="stylesheet" href="${css}">`
export { penned }

/** Words longer than their slip show how they begin as soon as nobody writes in them. */
addEventListener('focusout', event => {
  const [left] = event.composedPath()
  if (left.matches?.('.slip textarea')) left.scrollTop = 0
})
