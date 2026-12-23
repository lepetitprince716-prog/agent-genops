import { h } from '../dom.js'
import { desk } from '../state.js'
import { valueOf } from '../dials.js'

/** The first choice of a card whose folder holds a strip with one sample for each option. */
export function samples(set) {
  const strip = desk.card?.pictures?.samples, choice = strip && desk.card.settings.find(({ kind, stands_for }) => kind === 'choice' && !stands_for)
  if (!choice) return []
  const options = Object.entries(choice.options), now = valueOf(choice.id)
  return h('div', { class: 'samples', role: 'radiogroup', 'aria-label': choice.name, style: `--of:${options.length}` }, ...options.map(([id, name], place) => h('label', { class: 'opt', 'data-pen': 'ring' },
    h('input', { type: 'radio', name: choice.id, value: id, checked: id === now, onchange: () => set({ [choice.id]: id }) }),
    h('b', { style: `background-image:url("${strip}");--place:${place}` }), h('span', {}, name))))
}
