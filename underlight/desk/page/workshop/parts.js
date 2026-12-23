import { h } from '../dom.js'
import { icon } from '../icons.js'
import { say } from '../server.js'

export const act = (sign, words, given) => h('button', { type: 'button', class: 'act', ...given }, icon(sign), h('span', {}, words))

export const paper = () => h('div', { class: 'paper' })

/** The name is the person's, so it stands on their yellow slip. */
export function nameSlip(of) {
  const slip = h('label', { class: `slip ${of.called ? '' : 'empty'}` }, h('textarea', {
    rows: '1', placeholder: say('workshop.page.name'), 'aria-label': say('workshop.page.name'), maxlength: '60', oninput: event => { of.called = event.target.value.replace(/\n/g, ' '); slip.classList.toggle('empty', !of.called) },
    onkeydown: event => { if (event.key === 'Enter') event.preventDefault() }
  }))
  slip.firstChild.value = of.called ?? ''
  return slip
}
