import { h } from '../dom.js'
import { say, spoken } from '../server.js'

export const face = (item, width) => `/underlight/drawers/face/${item.id}?width=${width}&at=${item.face}`

const groupOf = { style: item => item.worn ? 'worn' : item.state, base: item => item.way }

/** One drawer full of pictures, with a heading wherever another group begins. */
export function tiles(place, state, { pick, more, node, allow, away }) {
  const picture = state.on === 'picture'
  let group = ''
  const parts = state.items.flatMap(item => {
    const title = picture ? item.begins && when(item.made) : heading(state, groupOf[state.on](item), node)
    const begins = title && title !== group
    if (title) group = title
    return [begins && h('h3', {}, title), picture ? painting(item, pick) : tile(item, state.on, pick)].filter(Boolean)
  })
  const end = h('div', { class: 'end' },
    state.unread > 0 && h('p', { class: 'soft', role: 'status' }, say('drawers.reading', { count: state.unread })),
    picture && !node && state.items.length > 0 && h('label', {}, h('input', { type: 'checkbox', checked: state.tellAi, onchange: event => allow(event.target.checked) }), say('drawers.tell_ai')),
    !node && h('button', { type: 'button', class: 'quiet', onclick: away }, say('drawers.away')))
  const none = !parts.length && !state.unread && h('p', { class: 'soft' }, state.words ? say('drawers.none.words', { words: state.words }) : say('drawers.none'))
  place.replaceChildren(...[none, h('div', { class: picture ? 'sittings' : state.on === 'base' ? 'tiles wide' : 'tiles' }, ...parts), end].filter(Boolean))
  if (state.items.length < state.total) {
    const watcher = new IntersectionObserver(([seen]) => { if (seen.isIntersecting) { watcher.disconnect(); more() } }, { root: place, rootMargin: '1200px' })
    watcher.observe(end)
  }
}

function heading({ on, hand }, group, node) {
  if (group === 'worn' && node) return say('drawers.group.here')
  if (on === 'style' && !hand.known && group !== 'worn') return say('drawers.group.all')
  if (on === 'base' && node && group !== 'in_hand') return say('drawers.group.all')
  return say(`drawers.group.${group}`, { model: hand.name })
}

function tile(item, on, pick) {
  const below = on === 'base' ? item.kind : item.state === 'other' ? say('drawers.needs', { model: item.needs || say('drawers.another_model') }) : item.state === 'unsure' ? item.made_for : ''
  return h('button', { type: 'button', class: 'tile', 'data-id': item.id, onclick: () => pick(item) },
    h('span', { class: item.face ? 'face' : 'face bare' }, item.face ? h('img', { src: face(item, 480), alt: '', loading: 'lazy', decoding: 'async', onerror: event => event.target.replaceWith(say('drawers.no_picture')) }) : say('drawers.no_picture')),
    h('span', {}, h('span', { class: 'name' }, item.name), below && h('span', { class: 'soft' }, below)))
}

const painting = (item, pick) => h('button', { type: 'button', class: 'tile', 'data-id': item.id, style: `--shape: ${Math.min(Math.max(item.width / item.height || 1, 0.5), 2.4)}`, onclick: () => pick(item) },
  h('img', { src: face(item, 480), alt: item.says || say('drawers.a_picture'), loading: 'lazy', decoding: 'async' }))

const when = made => new Intl.DateTimeFormat(spoken(), { dateStyle: 'long', timeStyle: 'short' }).format(new Date(made * 1000))
