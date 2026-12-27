import { h } from '../dom.js'
import { say } from '../server.js'

export function putAway(place, { items }, { act, back }) {
  place.replaceChildren(h('div', { class: 'end' },
    h('button', { type: 'button', class: 'quiet', onclick: back }, say('drawers.back')), h('h2', {}, say('drawers.away')),
    items.length ? h('ul', { class: 'list' }, ...items.map(item => h('li', {}, h('p', {}, item.name), h('button', { type: 'button', onclick: () => act('use_thing', { id: item.id, do: 'bring_back' }) }, say('drawers.bring_back')))))
      : h('p', { class: 'soft' }, say('drawers.away.none'))))
  place.querySelector('button').focus()
}
