import { h } from './dom.js'
import { known, say } from './server.js'
import { desk, model as modelNow, show, top } from './state.js'
import { dials, giveBack, isHeld, presets, set, switches, tryFive, valueOf, wordOf } from './dials.js'
import { wears } from './wearing.js'

/** The card on the table, the choice of model where there is one, and as many of its dials as the person wants to see. */
export function controls() {
  const card = desk.card
  if (!card) return []
  const more = desk.depth !== 'first', all = desk.depth === 'all'
  const size = more && dials().some(dial => dial.id === 'width')
  return [
    desk.cards.length > 1 && options('card', say('desk.card'), Object.fromEntries(desk.cards.map(other => [other.id, other.name])), card.id, [], chosen => {
      Object.assign(desk, { card: desk.cards.find(other => other.id === chosen), touched: {}, model: '', unsent: true })
      show()
    }),
    card.models.length > 1 && options('model', say(known(`card.${card.id}.kind`) ? `card.${card.id}.kind` : 'desk.model'), Object.fromEntries(card.models.map(other => [other.id, other.name])), modelNow(), desk.model ? ['model'] : [], chosen => { desk.model = chosen; desk.unsent = true; show() }),
    ...presets().map(preset => {
      const names = [...new Set(Object.values(preset.stands_for).flatMap(Object.keys))]
      return options(preset.id, preset.name, preset.options, wordOf(preset), isHeld(names) ? names : [], word => set(preset.stands_for[word]))
    }),
    size && row(say('cards.dial.size'), ['width', 'height'], 'size', number(dials().find(dial => dial.id === 'width')), h('span', {}, '×'), number(dials().find(dial => dial.id === 'height'))),
    ...(more ? dials().filter(dial => !['width', 'height'].includes(dial.id)) : []).map(dial => dial.tried
      ? row(dial.name, [dial.id], 'list', list(dial, all), five(dial))
      : row(dial.name, [dial.id], 'number', ...slider(dial), five(dial))),
    ...(more ? switches() : []).map(({ id, name }) => row(name, [id], 'switch', h('input', { type: 'checkbox', id: `dial-${id}`, 'aria-label': name, checked: Boolean(valueOf(id)), onchange: event => set({ [id]: event.target.checked }) }))),
    all && card.settings.some(setting => setting.kind === 'seed') && row(say('cards.dial.seed'), ['seed'], 'size', number({ id: 'seed', name: say('cards.dial.seed'), low: 0, high: Number.MAX_SAFE_INTEGER, step: 1 }), five({ id: 'seed', name: say('cards.dial.seed') })),
    ...wears(),
    Object.keys(desk.touched).length + Boolean(desk.model) > 0 && h('button', { type: 'button', class: 'all-back', onclick: () => giveBack([...Object.keys(desk.touched), 'model']) }, say('cards.give_back_all'))
  ]
}

const mark = (name, held) => held.length > 0 && h('button', { type: 'button', class: 'mark', 'aria-label': say('desk.give_back', { name }), title: say('desk.give_back', { name }), onclick: () => giveBack(held) })

function row(name, ids, kind, ...inside) {
  const held = ids.filter(id => id in desk.touched)
  return h('div', { class: `row ${kind} ${held.length ? 'yours' : ''}`, role: 'group', 'aria-label': name }, h('span', {}, name, mark(name, held)), h('div', { class: 'set' }, ...inside))
}

const fitted = (dial, value) => Number((dial.low + Math.round((Math.min(Math.max(value, dial.low), dial.high) - dial.low) / dial.step) * dial.step).toFixed(4))

function number(dial) {
  return h('input', { type: 'number', id: `dial-${dial.id}`, 'aria-label': dial.name, min: String(dial.low), max: String(dial.high), step: String(dial.step), value: String(valueOf(dial.id) ?? ''), onchange: event => {
    const value = event.target.valueAsNumber
    if (Number.isNaN(value)) event.target.value = valueOf(dial.id) ?? ''
    else set({ [dial.id]: event.target.value = fitted(dial, value) })
  } })
}

function slider(dial) {
  const typed = number(dial)
  return [h('input', { type: 'range', 'aria-label': dial.name, min: String(dial.low), max: String(dial.high), step: String(dial.step), value: String(valueOf(dial.id)),
    oninput: event => { typed.value = event.target.value }, onchange: event => set({ [dial.id]: Number(event.target.value) }) }), typed]
}

function list(dial, all) {
  const now = valueOf(dial.id)
  const names = [...new Set([...dial.tried, now, ...(all ? dial.all : [])])]
  return h('select', { id: `dial-${dial.id}`, 'aria-label': dial.name, onchange: event => set({ [dial.id]: event.target.value }) }, ...names.map(name => h('option', { value: name, selected: name === now }, name)))
}

/** Only from a picture that lies there as the settings say. */
const five = dial => top()?.state === 'done' && !desk.unsent && desk.cards.some(card => card.id === top().card) &&
  h('button', { type: 'button', class: 'five', 'aria-label': `${dial.name}: ${say('desk.try_five')}`, onclick: () => tryFive(dial.id) }, say('desk.try_five'))

function options(id, name, choices, value, held, change) {
  return h('fieldset', { class: `row ${held.length ? 'yours' : ''}` }, h('legend', {}, name, mark(name, held)),
    h('div', { class: 'options' }, ...Object.entries(choices).map(([choice, words]) => h('label', {},
      h('input', { type: 'radio', name: `setting-${id}`, value: choice, checked: choice === value, onchange: () => change(choice) }), h('span', {}, words)))))
}
