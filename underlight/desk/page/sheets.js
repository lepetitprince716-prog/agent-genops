import { fill, h } from './dom.js'
import { say, spoken } from './server.js'
import { desk, nameOf, pictureAt, show } from './state.js'
import { lift, newSheet } from './actions.js'
import { trail, wayKey } from './way.js'
import { icon } from './icons.js'
import { choosePicture } from './colours/drop.js'

function laid(name, file, title, { number, ...given }) {
  const blank = () => h('i', {}, icon('image'))
  return h('button', { type: 'button', class: 'laid', 'aria-label': title, ...given, onclick: () => { desk.open = ''; show(); given.onclick() } },
    file ? h('img', { src: pictureAt(name, file, 320) + (number ? `&number=${number}` : ''), alt: '', loading: 'lazy', onerror: event => event.target.replaceWith(blank()) }) : blank(), h('span', { class: 'theirs' }, title))
}

/** The drawer of one's own pictures: how the one on the table came about, then all the others. */
export function heap(place) {
  const { sheet } = desk, others = desk.sheets.filter(other => other.id !== sheet?.id)
  const drawn = (sheet?.versions ?? []).filter(version => version.picture)
  fill(place, [spoken(), sheet?.id, wayKey(), others], () => h('div', { class: `heap ${drawn.length > 1 ? 'two' : ''}` },
    drawn.length > 1 && h('section', { class: 'sheet goes' }, h('div', { class: 'paper' }), trail()),
    h('div', { class: 'pile' },
      h('button', { type: 'button', class: 'laid', onclick: () => newSheet() }, h('i', {}, icon('pen')), h('span', {}, say('desk.new_sheet'))),
      desk.cards.some(({ id }) => id === 'own') && h('button', { type: 'button', class: 'laid', onclick: () => { desk.open = ''; show(); choosePicture() } }, h('i', {}, icon('image')), h('span', {}, say('desk.title.bring'))),
      ...others.map(other => laid(nameOf(other.id, other.picture), other.picture && other.file, other.title, { number: other.number, onclick: () => lift(other.id) })))))
}
