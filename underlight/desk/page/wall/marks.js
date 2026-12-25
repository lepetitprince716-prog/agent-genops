import { composes, h, fill } from '../dom.js'
import { spoken } from '../server.js'
import { act } from '../sign.js'
import { inTheirHand } from '../tool/tool.js'
import { ratingOf, saidOf, say, wantPart } from './rating.js'
import { word } from './place.js'

const PARTS = ['moment', 'subject', 'view', 'light', 'manner']
export const partsOf = (version, number) => version.pieces[number - 1].facts.parts ?? []

/** What one says of a draft: which of its five words comes again, and sentences, each with its place on the picture. `film` is the element the picture lies in. */
export function marks(version, number, film) {
  const five = h('div', { class: 'contents' }), lines = h('div', { class: 'contents' }), pins = h('div', { class: 'contents' })
  const slip = h('input', { type: 'text', class: 'one-line', maxlength: '300', enterkeyhint: 'done', autocomplete: 'off', 'aria-label': word('write'), placeholder: word('write'), onblur: leave, onkeydown: event => { if (event.key === 'Enter' && !composes(event)) { event.preventDefault(); written() } } })
  inTheirHand(slip)
  /** The sentence a touch on the picture gives its place, or the place the next sentence gets. */
  let pointing = '', spot = null
  const now = () => saidOf(version, number)

  function written() {
    const words = slip.value.trim()
    if (!words) return
    slip.value = ''
    if (!now().some(one => one.words === words)) say(version, null, { number, words, ...spot && { at: spot } })
    pointing = spot ? '' : words
    spot = null
    draw()
  }

  /** A place nobody says anything about is let go. */
  function leave() {
    written()
    if (document.hasFocus()) spot = null
    draw()
  }

  film.append(pins)
  film.addEventListener('click', event => {
    written()
    const box = film.getBoundingClientRect(), at = [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height].map(share => Math.round(Math.min(Math.max(share, 0), 1) * 1000) / 1000)
    const its = now().find(one => one.words === pointing)
    if (its) say(version, its, { ...its, at })
    else { spot = at; slip.focus({ preventScroll: true }) }
    draw()
  })

  function draw() {
    slip.placeholder = spot ? word('write.here') : word('write')
    const said = now(), { want } = ratingOf(version), parts = partsOf(version, number), placed = said.filter(one => one.at)
    fill(five, [spoken(), want], () => parts.some(Boolean) ? h('div', { class: 'five-words', role: 'group', 'aria-label': word('five.again') }, h('span', { class: 'quiet' }, word('five.again')),
      h('div', {}, ...parts.map((part, place) => part && h('button', { type: 'button', 'aria-label': `${word(`five.${PARTS[place]}`)} ${part}`, 'aria-pressed': String(want.some(one => one.number === number && one.part === PARTS[place])), onclick: () => wantPart(version, number, PARTS[place]) }, part)))) : [])
    fill(lines, [spoken(), said, pointing], () => [
      ...said.map(one => h('div', { class: 'wrote' }, h('button', { type: 'button', 'aria-pressed': String(one.words === pointing), onclick: () => { pointing = one.words; draw() } }, placed.length > 1 && one.at && h('b', {}, String(placed.indexOf(one) + 1)), one.words), act('close', '', { 'aria-label': word('write.away'), onclick: () => say(version, one) }))),
      said.some(one => one.words === pointing && !one.at) && h('p', { class: 'quiet', role: 'status' }, word('write.place'))])
    fill(pins, [placed, spot], () => [...placed.map((one, place) => pin(one.at, placed.length > 1 ? place + 1 : '')), spot && pin(spot, '')])
  }
  draw()
  return { five, wrote: h('div', { class: 'writes-on' }, lines, slip), draw }
}

const pin = ([across, down], number) => h('i', { class: 'pin', style: `left:${across * 100}%;top:${down * 100}%` }, number && h('b', {}, String(number)))
