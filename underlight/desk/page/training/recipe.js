import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { ruler } from '../knobs/ruler.js'
import { act, school, show } from './state.js'
import { quiet } from './parts.js'

const shown = value => value === null || value === undefined ? '' : Array.isArray(value) ? value.join('\n') : typeof value === 'number' && value !== 0 && Math.abs(value) < 0.001 ? value.toExponential() : String(value)
const same = (one, other) => JSON.stringify(one) === JSON.stringify(other)
const grows = ({ least, most }) => least > 0 && most / least >= 16

export async function open(data) {
  school.open = school.open === 'recipe' ? '' : 'recipe'
  show()
  if (school.open) await hear(data)
}

async function hear(data) {
  const answer = await ask('train_recipe', { training: data.id })
  if (answer.ok) Object.assign(school, { recipe: answer.result, recipeOf: data.mark })
  else school.trouble = answer.trouble
  show()
}

async function change(data, values) {
  const changed = await act('train_recipe', { training: data.id, change: values })
  if (changed) Object.assign(school, { recipe: changed, recipeOf: school.data.mark })
  else await hear(data)
  show()
}

let made = { of: '', knobs: new Map() }

/** The few that matter as rulers, the dot at the value of the recipe. They stay where they are while something changes, so that a hand on them is never pushed off. */
export function draw(place, data) {
  const { recipe } = school
  place.hidden = school.open !== 'recipe'
  if (place.hidden || !recipe) return
  if (recipe.can_change && school.recipeOf !== data.mark && !school.busy) { school.recipeOf = data.mark; hear(data) }
  const rows = recipe.can_change ? recipe.rows.filter(row => row.ruler) : [], of = [spoken(), data.id, ...rows.map(row => `${row.name} ${row.is} ${row.shipped}`)].join('|')
  if (made.of !== of || !place.querySelector('.values')) {
    made = { of, knobs: new Map(rows.map(row => [row.name, knob(data, row)])) }
    place.replaceChildren(h('p', { class: 'large sum' }), h('div', { class: 'values' }, ...[...made.knobs.values()].map(one => one.element)), h('div', { class: 'all' }))
  }
  for (const row of rows) made.knobs.get(row.name).set({ value: row.value, held: !same(row.value, row.shipped) })
  const { steps, pictures, save_every } = recipe
  place.querySelector('.sum').textContent = say('training.page.recipe.sum', { pictures, looks: recipe.rows.find(row => row.name === 'looks').value, steps, save_every })
  fill(place.querySelector('.all'), [spoken(), data.id, recipe, school.table, school.added], () => below(data))
}

function knob(data, row) {
  const name = say(`training.knob.${row.name}`)
  let now = row.value
  return ruler({
    knob: { id: row.name, name, title: row.is === row.name ? '' : row.is, low: row.least, high: row.most, step: row.step || undefined, grows: grows(row), tested: row.shipped }, say,
    turned: value => { now = value },
    letGo: () => change(data, { [row.name]: now })
  })
}

function below(data) {
  const { rows, from, can_change, more = {} } = school.recipe
  const other = rows.filter(row => !same(row.value, row.shipped)), added = school.added.filter(name => name in more)
  return [
    h('div', { class: 'more-of-it' },
      quiet(say(school.table ? 'training.page.recipe.fewer' : 'training.page.recipe.all'), () => { school.table = !school.table; show() }),
      can_change && other.length > 0 && quiet(say('training.page.recipe.back'), () => change(data, Object.fromEntries(other.map(row => [row.name, null]))))),
    school.table && h('p', {}, from),
    school.table && h('table', {},
      h('thead', {}, h('tr', {}, h('th', {}, ''), h('th', {}, say('training.page.recipe.this')), h('th', {}, say('training.page.recipe.shipped')), h('th', {}, ''))),
      h('tbody', {}, ...rows.map(row => line(data, row, can_change)), ...added.map(name => line(data, { name, is: name, value: null, shipped: null, ...more[name] }, can_change)))),
    school.table && can_change && Object.keys(more).length > added.length && h('select', { 'aria-label': say('training.page.recipe.add'), onchange: event => { school.added = [...added, event.target.value]; show() } },
      h('option', { value: '', disabled: true, selected: true }, say('training.page.recipe.add')), ...Object.keys(more).filter(name => !added.includes(name)).map(name => h('option', { value: name }, name)))
  ]
}

function line(data, row, open) {
  const yours = !same(row.value, row.shipped)
  return h('tr', { class: yours ? 'yours' : '' },
    h('th', { scope: 'row' }, row.is),
    h('td', {}, open ? writes(data, row) : shown(row.value)),
    h('td', {}, open && yours ? h('button', { type: 'button', 'aria-label': say('training.page.recipe.give_back', { name: row.is }), onclick: () => change(data, { [row.name]: null }) }, shown(row.shipped) || '–') : shown(row.shipped)),
    h('td', {}, row.why))
}

function writes(data, row) {
  const known = { 'aria-label': row.is }, set = value => change(data, { [row.name]: value })
  if ('least' in row) return h('input', { ...known, type: 'text', inputmode: 'decimal', value: shown(row.value), onchange: ({ target }) => target.value.trim() ? set(Number(target.value.replace(',', '.'))) : set(null) })
  const choices = row.choices ?? (row.kind === 'switch' ? [true, false] : null)
  if (choices) return h('select', { ...known, onchange: ({ target }) => set(choices[target.value]) }, row.value === null && h('option', { value: '', disabled: true, selected: true }, ''), ...choices.map((choice, place) => h('option', { value: String(place), selected: same(choice, row.value) }, String(choice))))
  return h('textarea', { ...known, rows: '2', spellcheck: false, onchange: ({ target }) => set(target.value.split('\n').map(text => text.trim()).filter(Boolean)) }, shown(row.value))
}
