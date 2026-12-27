import { h } from './dom.js'
import { icon } from './icons.js'

/** A quiet button: a sign and its words. With `href` it is a link. */
export const act = (sign, words, given) => h(given.href ? 'a' : 'button', { ...(!given.href && { type: 'button' }), ...given, class: `act ${given.class ?? ''}` }, icon(sign), h('span', {}, words))
