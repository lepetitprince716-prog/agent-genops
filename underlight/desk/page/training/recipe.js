import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { act, school, show } from './state.js'
import { quiet } from './parts.js'

const shown = value => value === null || value === undefined ? '' : Array.isArray(value) ? value.join('\n') : typeof value === 'number' && value !== 0 && Math.abs(value) < 0.001 ? value.toExponential().replace('e', 'e') : String(value)
const same = (one, other) => JSON.stringify(one) === JSON.stringify(other)

/** Everything the trainer is told, beside the values of the recipe as it came, for whoever wants to know. */
export const recipe = {
  async open(data) {
    if (school.recipe) school.recipe = null
    else {
      const answer = await ask('train_recipe', { training: data.id })
      if (answer.ok) school.recipe = answer.result
      else school.trouble = answer.trouble
    }
    show()
  },
  table(data) {
    const { rows, steps, pictures, save_every, from, can_change } = school.recipe
    const change = async (name, value) => { const changed = await act('train_recipe', { training: data.id, change: { [name]: value } }); if (changed) { school.recipe = changed; show() } }
    const other = rows.filter(row => !same(row.value, row.shipped))
    return h('div', { class: 'recipe' },
      h('p', { class: 'large' }, say('training.page.recipe.sum', { pictures, looks: rows.find(row => row.name === 'looks').value, steps, save_every })),
      h('p', {}, from),
      can_change && other.length > 0 && quiet(say('training.page.recipe.back'), () => Promise.resolve(act('train_recipe', { training: data.id, change: Object.fromEntries(other.map(row => [row.name, row.shipped])) })).then(changed => { if (changed) { school.recipe = changed; show() } })),
      h('table', {},
        h('thead', {}, h('tr', {}, h('th', {}, ''), h('th', {}, say('training.page.recipe.this')), h('th', {}, say('training.page.recipe.shipped')), h('th', {}, ''))),
        h('tbody', {}, ...rows.map(row => h('tr', { class: same(row.value, row.shipped) ? '' : 'yours' },
          h('th', { scope: 'row' }, row.is),
          h('td', {}, 'least' in row ? h('input', { type: 'text', inputmode: 'decimal', value: shown(row.value), 'aria-label': row.is, onchange: event => change(row.name, Number(event.target.value)) }) : shown(row.value)),
          h('td', {}, can_change && 'least' in row && !same(row.value, row.shipped) ? h('button', { type: 'button', 'aria-label': say('training.page.recipe.give_back', { name: row.is }), onclick: () => change(row.name, row.shipped) }, shown(row.shipped)) : shown(row.shipped)), h('td', {}, row.why))))))
  }
}
