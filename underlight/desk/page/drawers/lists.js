import { h } from '../dom.js'
import { say } from '../server.js'

export function putAway(place, { items }, { act, back }) {
  place.replaceChildren(h('div', { class: 'end' },
    h('button', { type: 'button', class: 'quiet', onclick: back }, say('drawers.back')), h('h2', {}, say('drawers.away')),
    items.length ? h('ul', { class: 'list' }, ...items.map(item => h('li', {}, h('p', {}, item.name), h('button', { type: 'button', onclick: () => act('use_thing', { id: item.id, do: 'bring_back' }) }, say('drawers.bring_back')))))
      : h('p', { class: 'soft' }, say('drawers.away.none'))))
  place.querySelector('button').focus()
}

const DOES = { offered: 'add_pack', newer: 'add_pack', here: 'take_back_pack' }

/** Node packs, told and changed by the operations of the part that knows them. */
export function packs(place, { packs }, act) {
  place.replaceChildren(h('ul', { class: 'list' }, ...packs.map(pack => h('li', {},
    h('h3', {}, pack.name), h('p', {}, pack.does), h('p', { class: 'soft' }, [pack.have && say('drawers.pack.have', { version: pack.have }), pack.terms, DOES[pack.state] === 'add_pack' && `${pack.megabytes} MB`].filter(Boolean).join(' · ')),
    DOES[pack.state] && h('button', { type: 'button', onclick: () => act(DOES[pack.state], { pack: pack.id }) }, say(`drawers.pack.${pack.state}`))))))
}
