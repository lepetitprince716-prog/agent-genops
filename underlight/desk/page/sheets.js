import { fill, h } from './dom.js'
import { say, spoken } from './server.js'
import { desk, nameOf, pictureAt, show } from './state.js'
import { lift, newSheet, putOnTop } from './actions.js'
import { icon } from './icons.js'

function laid(name, file, title, given) {
  const blank = () => h('i', {}, icon('image'))
  return h('button', { type: 'button', class: 'laid', 'aria-label': title, ...given, onclick: () => { desk.open = ''; show(); given.onclick() } },
    file ? h('img', { src: pictureAt(name, file, 320), alt: '', loading: 'lazy', onerror: event => event.target.replaceWith(blank()) }) : blank(), h('span', {}, title))
}

const said = version => version.idea || desk.cards.find(card => card.id === version.card)?.name || ''

/** The drawer of one's own pictures: how the one on the table came about, then all the others. */
export function heap(place) {
  const { sheet } = desk, others = desk.sheets.filter(other => other.id !== sheet?.id)
  const drawn = (sheet?.versions ?? []).filter(version => version.picture)
  fill(place, [spoken(), sheet?.id, sheet?.now, drawn.map(version => [version.id, version.picture]), others], () => h('div', { class: 'heap' },
    drawn.length > 1 && [h('h2', {}, say('desk.title.this_one')), h('div', {}, ...drawn.map(version => laid(nameOf(sheet.id, version.id), version.picture, said(version), { 'aria-current': version.id === sheet.now ? 'true' : null, onclick: () => putOnTop(version.id) })))],
    drawn.length > 1 && others.length > 0 && h('h2', {}, say('desk.title.others')),
    h('div', {},
      h('button', { type: 'button', class: 'laid', onclick: () => newSheet() }, h('i', {}, icon('pen')), h('span', {}, say('desk.new_sheet'))),
      ...others.map(other => laid(nameOf(other.id, other.picture), other.picture && other.file, other.title, { onclick: () => lift(other.id) })))))
}
