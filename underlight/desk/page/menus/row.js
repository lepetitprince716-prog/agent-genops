import { h } from '../dom.js'
import { say } from '../server.js'
import { icon } from '../icons.js'
import { face as faceOf } from '../drawers/tiles.js'
import { love, loved } from './server_side.js'

/** The picture the drawers have of a file: the same scene drawn by each of ours, and of the person's own the newest drawn with it. */
export const face = item => h('span', { class: 'menu-face' }, item?.face && h('img', { src: faceOf(item, 240), alt: '', decoding: 'async', onerror: event => event.target.remove() }))

/** One line of a menu: its picture, its name, what it is good for, and the heart. */
export function row({ kind, id, name, line = '', picture, on, take, add, inside }) {
  const isLoved = loved[kind].includes(id)
  return h('li', { class: `menu-row ${on ? 'now' : ''}`, 'data-id': id },
    h('button', { type: 'button', class: 'menu-take', 'aria-pressed': String(Boolean(on)), onclick: take }, picture, h('span', {}, h('b', {}, name), line && h('small', {}, line))),
    add && h('button', { type: 'button', class: 'menu-sign adds', 'aria-label': say('menus.add', { name }), title: say('menus.add', { name }), onclick: add }, icon('plus')),
    h('button', { type: 'button', class: 'menu-sign heart', 'aria-pressed': String(isLoved), 'aria-label': say('menus.love', { name }), title: say('menus.love', { name }), onclick: () => love(kind, id) }, icon('heart')),
    inside)
}

/** What has a heart lies on top, a little apart. The order is settled when the menu opens, so that nothing moves away under the pointer. */
export function inOrder(kind, all, worn, before) {
  const first = [...new Set([...worn, ...loved[kind]])]
  const order = before ?? first.filter(id => all.some(one => one.id === id))
  const top = order.map(id => all.find(one => one.id === id)).filter(Boolean), rest = all.filter(one => !order.includes(one.id))
  return { order, top, rest }
}
export const laid = ({ top, rest }, make) => h('ul', { class: 'menu-list' }, ...top.map(make), top.length && rest.length ? h('li', { class: 'menu-gap', 'aria-hidden': 'true' }) : null, ...rest.map(make))
