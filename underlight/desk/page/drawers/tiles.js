import { h } from '../dom.js'
import { say, spoken } from '../server.js'

export const face = (item, width) => `/underlight/drawers/face/${item.id}?width=${width}&at=${item.face}`

const groupOf = { style: item => item.worn ? 'worn' : item.helper ? 'helper' : item.state, base: item => item.way }

/** The file itself, as it was drawn. */
export function original({ file }) {
  const at = file.replaceAll('\\', '/'), cut = at.lastIndexOf('/')
  return `/api/view?${new URLSearchParams({ filename: at.slice(cut + 1), subfolder: at.slice(0, Math.max(cut, 0)), type: 'output' })}`
}

/** One drawer full of pictures, with a heading wherever another group begins. */
export function tiles(place, state, { pick, more, node, allow, away, teach }) {
  const picture = state.on === 'picture'
  let group = '', own = teach && state.on === 'style' && (!state.words || !state.items.length) && teaching(teach)
  const sittings = picture ? dated(state.items) : new Map()
  const parts = state.items.flatMap(item => {
    const title = picture ? sittings.get(item) : state.alone ? item.group : heading(state, groupOf[state.on](item), node)
    const begins = title && title !== group
    if (title) group = title
    // Beside the styles somebody could take, never among those that are worn or are none.
    const first = begins && !item.worn && own
    if (first) own = null
    return [first && item.helper && first, begins && picture && item !== state.items[0] && REST(), begins && h('h3', {}, title), !item.helper && first, picture ? painting(item, pick, state.alone?.picked?.(item)) : state.alone?.hearts ? h('div', { class: 'thing' }, tile(item, state.on, pick), heart(item, state.alone.hearts)) : tile(item, state.on, pick)].filter(Boolean)
  })
  if (own) parts.push(own)
  if (picture) parts.push(REST())
  const end = h('div', { class: 'end' },
    state.unread > 0 && h('p', { class: 'soft', role: 'status' }, say('drawers.reading', { count: state.unread })),
    picture && !node && state.items.length > 0 && h('label', {}, h('input', { type: 'checkbox', checked: state.tellAi, onchange: event => allow(event.target.checked) }), say('drawers.tell_ai')),
    !node && h('button', { type: 'button', class: 'quiet', onclick: away }, say('drawers.away')))
  const none = !state.items.length && !state.unread && !(state.above && !state.words) && h('p', { class: 'soft' }, state.words ? say('drawers.none.words', { words: state.words }) : say('drawers.none'))
  place.replaceChildren(...[state.above, none, h('div', { class: picture ? 'sittings' : state.on === 'base' ? 'tiles wide' : 'tiles' }, ...parts), end].filter(Boolean))
  if ((state.all ?? state.items.length) < state.total) {
    const watcher = new IntersectionObserver(([seen]) => { if (seen.isIntersecting) { watcher.disconnect(); more() } }, { root: place, rootMargin: '1200px' })
    watcher.observe(end)
  }
}

function heading({ on, hand }, group, node) {
  if (group === 'worn' && node) return say('drawers.group.here')
  if (on === 'style' && !hand.known && !['worn', 'helper'].includes(group)) return say('drawers.group.all')
  if (on === 'base' && node && group !== 'in_hand') return say('drawers.group.all')
  return say(`drawers.group.${group}`, { model: hand.name })
}

const HEART = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.2C5.6 15.6 3 12.4 3 8.9 3 6.3 5 4.4 7.5 4.4c1.8 0 3.4 1 4.5 2.8 1.1-1.8 2.7-2.8 4.5-2.8C19 4.4 21 6.3 21 8.9c0 3.5-2.6 6.7-9 11.3z"/></svg>'

export function heart(item, { is, turn, words }) {
  const its = h('button', { type: 'button', class: 'heart', 'aria-pressed': String(is(item)), 'aria-label': words(item), title: words(item), onclick: () => its.setAttribute('aria-pressed', String(turn(item))) })
  its.innerHTML = HEART
  return its
}

function tile(item, on, pick) {
  const below = on === 'base' ? item.kind : item.group || item.good_for ? item.good_for : item.state === 'other' ? say('drawers.needs', { model: item.needs || say('drawers.another_model') }) : item.state === 'unsure' ? item.made_for : ''
  return h('button', { type: 'button', class: 'tile', 'data-id': item.id, onclick: () => pick(item) },
    h('span', { class: item.face ? 'face' : 'face bare' }, item.face ? h('img', { src: face(item, 480), alt: '', loading: 'lazy', decoding: 'async', onerror: event => event.target.replaceWith(say('drawers.no_picture')) }) : say('drawers.no_picture')),
    h('span', {}, h('span', { class: 'name' }, item.name), below && h('span', { class: 'soft' }, below)))
}

const PEN = '<svg viewBox="10 -2 160 200" aria-hidden="true"><path class="drawn" d="M27 151c9-17 22-31 33-29 11 3-9 26 1 28 11 2 17-24 28-22 8 2-3 17 5 20 7 2 14-7 20-13"/><path class="wood" d="M108 121l5-20 13 10z"/><path class="tip" d="M108 121l2-8 5 4z"/><path class="stem" d="M113 101l28-48 14 9-29 49z"/><path class="edge" d="M118 104l29-47"/></svg>'

function teaching(teach) {
  const face = h('span', { class: 'face own' })
  face.innerHTML = PEN
  return h('button', { type: 'button', class: 'tile', 'data-id': 'teach', onclick: teach }, face, h('span', {}, h('span', { class: 'name' }, say('drawers.teach')), h('span', { class: 'soft' }, say('drawers.teach.from'))))
}

const painting = (item, pick, picked) => h('button', { type: 'button', class: 'tile', 'data-id': item.id, 'aria-pressed': picked === null || picked === undefined ? null : String(picked), style: `--shape: ${Math.min(Math.max(item.width / item.height || 1, 0.3), 4).toFixed(4)}`, onclick: () => pick(item) },
  h('img', { src: face(item, 480), 'data-width': '480', 'data-face': item.face, alt: item.says || say('drawers.a_picture'), loading: 'lazy', decoding: 'async' }))

/** A day is said once. Only where it has several sittings their times are said as well. */
function dated(items) {
  const said = (made, how) => new Intl.DateTimeFormat(spoken(), how).format(new Date(made * 1000)), year = new Date().getFullYear()
  const dayOf = ({ made }) => said(made, { month: 'long', day: 'numeric', ...new Date(made * 1000).getFullYear() !== year && { year: 'numeric' } }), timeOf = ({ made }) => said(made, { timeStyle: 'short' })
  const begun = items.filter(({ begins }) => begins), many = day => begun.filter(one => dayOf(one) === day).length > 1
  return new Map(begun.map((one, n) => { const day = dayOf(one); return [one, [(!n || dayOf(begun[n - 1]) !== day) && day, many(day) && timeOf(one)].filter(Boolean).join('  ')] }))
}

/** What is left of the last row of a sitting, so that its pictures do not grow into it. */
const REST = () => h('i', { class: 'rest', 'aria-hidden': 'true' })
