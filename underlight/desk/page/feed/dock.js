import { h } from '../dom.js'
import { say, spoken } from '../server.js'
import { act } from '../sign.js'
import { desk, show } from '../state.js'
import { openEnvelope } from '../envelopes.js'
import { icon } from '../icons.js'
import { takeOff } from './taking_off.js'
import { onSlip } from './set.js'

/** The settings are called up from the slip: a pointer that rests on their sign unfolds them until it leaves, a press keeps them. */
const RESTS = 150, LEAVES = 400
let soon = 0, called = ''
export const isCalled = () => Boolean(called)

function call(how) {
  clearTimeout(soon)
  if (called === how) return
  called = how
  show()
}
const later = (how, after) => { clearTimeout(soon); soon = setTimeout(() => call(how), after) }

/** What unfolds takes part in the resting and leaving. */
export function heedPointer(place) {
  place.addEventListener('pointerenter', () => { if (called === 'rests') clearTimeout(soon) })
  place.addEventListener('pointerleave', event => { if (event.pointerType === 'mouse' && called === 'rests' && !document.querySelector('.knob-list')) later('', LEAVES) })
  // whoever turns something there wants to go on
  place.addEventListener('pointerdown', () => { if (called) call('stays') })
}
addEventListener('pointerdown', event => { if (called && !event.target.closest?.('.dealt, .settings-of, .knob-list, dialog, .answer')) call('') }, true)
addEventListener('keydown', event => {
  if (event.key !== 'Escape' || !called || event.defaultPrevented || document.querySelector('.knob-list, dialog[open]')) return
  event.preventDefault()
  event.stopImmediatePropagation()
  call('')
  document.querySelector('.settings-of')?.focus()
}, true)

const settings = () => h('button', { type: 'button', class: 'act settings-of', 'aria-expanded': String(Boolean(called)), onclick: () => call(called === 'stays' ? '' : 'stays'),
  onpointerenter: event => { if (event.pointerType === 'mouse' && !called) later('rests', RESTS) }, onpointerleave: event => { if (event.pointerType === 'mouse' && called !== 'stays') later('', LEAVES) } }, icon('tune'), h('span', {}, say('feed.settings')))

/** The line under the words: a picture of one's own, the settings and what was changed of them, and the key. */
export const line = key => [
  act('image', say('feed.picture'), { class: 'lays', title: say('feed.picture'), onclick: () => openEnvelope('mine') }),
  settings(),
  h('div', { class: 'changed-here' }, ...onSlip().map(its => h('button', { type: 'button', class: 'mine', title: say('feed.take_off', { name: its.words }), 'aria-label': say('feed.take_off', { name: its.words }), onclick: () => takeOff(its) }, h('span', {}, its.words), icon('close')))),
  key
]
export const lineKey = () => [spoken(), called, desk.touched, desk.model, desk.card.id]
