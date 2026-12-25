import { languageOf } from '/underlight/fonts/speaks.js'
import { composes, h } from '../dom.js'
import { say } from '../server.js'

/** A sheet from top to bottom: its title with what stands beside it, what lies on it, and the foot with the one button. */
export function sheet(step, { beside = [], share = null, foot = [], wide = false }, ...inside) {
  return [
    h('header', {}, h('h2', {}, say(`training.title.${step}`)), h('div', { class: 'beside' }, ...beside)),
    share !== null && h('div', { class: 'line', style: `--share: ${share}` }),
    h('div', { class: `body ${wide ? 'wide' : ''}`, tabindex: '-1' }, ...inside),
    h('footer', {}, ...foot)
  ]
}

/** The line across the top grows without the sheet being laid anew, so that a click never falls between two of them. */
export const grow = (place, share) => place.querySelector('.line')?.style.setProperty('--share', share)

export const main = (words, act, off = false) => h('button', { type: 'button', class: 'main', disabled: off, onclick: act }, words)
export const quiet = (words, act) => h('button', { type: 'button', class: 'quiet', onclick: act }, words)

/** Drawn round what is chosen. Yellow when the person chose it themselves. */
export function ring() {
  const place = document.createElement('span')
  place.className = 'ring'
  place.innerHTML = '<svg viewBox="0 0 100 40" preserveAspectRatio="none"><path vector-effect="non-scaling-stroke" d="M30 4C55-1 92 2 97 17C101 31 74 38 47 38C20 38 1 33 2 19C3 8 24 2 58 3"/></svg>'
  return place
}

export function choice(name, words, about, picked, choose) {
  return h('label', { class: `choice ${picked ? 'picked' : ''}` },
    h('input', { type: 'radio', name, checked: picked, onchange: choose }), h('span', { class: 'word' }, words, picked && ring()), about && h('span', { class: 'about' }, about))
}

/** Enter ends the writing. What was written is taken over when the field is left. */
const ended = event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); event.target.blur() } }

export const slip = (given, value = '') => {
  const field = h('textarea', { rows: '1', spellcheck: false, onkeydown: ended, ...given })
  field.value = value
  const speaks = () => { field.lang = languageOf(field.value || field.placeholder) }
  field.addEventListener('input', speaks)
  speaks()
  return h('div', { class: 'slip' }, field)
}

/** Drawing paper before anything is on it. */
export const paper = (...inside) => h('div', { class: 'paper' }, h('div', { class: 'ticks' }), h('div', {}, ...inside))

export async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    return true
  } catch {
    // some browsers refuse the first way and still know the old one
    const field = h('textarea', { class: 'unseen' })
    field.value = text
    document.body.append(field)
    field.select()
    const done = document.execCommand('copy')
    field.remove()
    return done
  }
}
