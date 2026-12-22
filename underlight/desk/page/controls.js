import { h } from './dom.js'
import { known, say } from './server.js'
import { desk, model as modelNow, show } from './state.js'
import { wears } from './wearing.js'

/** The card on the table, its settings as the card describes them, and the choice of model where there is one. */
export function controls(version) {
  const card = desk.card
  if (!card) return []
  const same = version?.card === card.id ? version : null
  const model = modelNow()
  const settings = card.settings.filter(setting => setting.kind !== 'seed' && (setting.only_for ?? [model]).includes(model)).map(setting => {
    const value = desk.touched[setting.id] ?? same?.settings[setting.id] ?? setting.default
    return row(setting, value, setting.id in desk.touched, chosen => { desk.touched = { ...desk.touched, [setting.id]: chosen }; touch() })
  })
  return [
    desk.cards.length > 1 && options('card', say('desk.card'), Object.fromEntries(desk.cards.map(other => [other.id, other.name])), card.id, false, chosen => {
      Object.assign(desk, { card: desk.cards.find(other => other.id === chosen), touched: {}, model: '' })
      touch()
    }),
    card.models.length > 1 && options('model', say(known(`card.${card.id}.kind`) ? `card.${card.id}.kind` : 'desk.model'), Object.fromEntries(card.models.map(other => [other.id, other.name])), model, Boolean(desk.model), chosen => { desk.model = chosen; touch() }),
    ...settings,
    ...wears()
  ]
}

function touch() {
  desk.unsent = true
  show()
}

function row(setting, value, touched, change) {
  if (setting.options) return options(setting.id, setting.name, setting.options, value, touched, change)
  if (setting.kind === 'switch') {
    return h('label', { class: `row switch ${touched ? 'yours' : ''}` }, h('span', {}, setting.name), h('input', { type: 'checkbox', checked: Boolean(value), onchange: event => change(event.target.checked) }))
  }
  if (setting.kind === 'number') {
    const shown = h('output', {}, String(value))
    return h('label', { class: `row number ${touched ? 'yours' : ''}` }, h('span', {}, setting.name),
      h('input', { type: 'range', min: String(setting.low), max: String(setting.high), step: String(setting.step), value: String(value), oninput: event => { shown.textContent = event.target.value }, onchange: event => change(Number(event.target.value)) }), shown)
  }
  if (setting.kind === 'words') {
    return h('label', { class: `row ${touched ? 'yours' : ''}` }, h('span', {}, setting.name), h('input', { type: 'text', value: value ?? '', onchange: event => change(event.target.value) }))
  }
  return null
}

function options(id, name, choices, value, touched, change) {
  return h('fieldset', { class: `row ${touched ? 'yours' : ''}` }, h('legend', {}, name),
    h('div', { class: 'options' }, ...Object.entries(choices).map(([choice, words]) => h('label', {},
      h('input', { type: 'radio', name: `setting-${id}`, value: choice, checked: choice === value, onchange: () => change(choice) }), h('span', {}, words)))))
}
