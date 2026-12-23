import { h } from './dom.js'
import { known, say } from './server.js'
import { desk, drawnFromWords, model as modelNow, show, top, turnedSince } from './state.js'
import { begin, layOut, turn } from './live.js'
import { canTry, dials, giveBack, presets, said, set, switches, tryFive, typed, valueOf, wordOf } from './dials.js'
import { icon } from './icons.js'
import { wears } from './wearing.js'

const SIZE = ['width', 'height']

/** The values of the card that draws from words: what changes the picture most comes first, as rulers. */
export function controls() {
  const card = desk.card, outside = desk.sheet?.outside, lies = ({ id, inside }) => outside ? outside.includes(id) : !inside, turned = dials().filter(dial => !SIZE.includes(dial.id) && lies(dial))
  const seed = card.settings.some(setting => setting.kind === 'seed') && valueOf('seed') !== undefined && { id: 'seed', name: say('cards.dial.seed'), low: 0, high: Number.MAX_SAFE_INTEGER, step: 1 }
  const words = said(), below = dial => words.filter(({ above }) => above && dial.id in above)
  return [
    ...turned.filter(dial => !dial.tried).flatMap(dial => [ruler(dial), ...below(dial).map(saying)]),
    dials().some(dial => dial.id === 'width' && lies(dial)) && row(say('cards.dial.size'), SIZE, size(), reach(SIZE)),
    ...turned.filter(dial => dial.tried).map(dial => row(dial.name, [dial.id], pick(dial.name, Object.fromEntries([...new Set([...dial.tried, valueOf(dial.id), ...dial.all])].map(name => [name, name])), valueOf(dial.id), value => set({ [dial.id]: value }), dial.id), five(dial))),
    !outside && card.models.length > 1 && row(say('cards.dial.model'), ['model'], pick(say('cards.dial.model'), Object.fromEntries(card.models.map(other => [other.id, other.name])), modelNow(), chosen => set({}, chosen), 'model')),
    ...outside || card.page ? [] : wears(),
    ...(outside ? [] : switches()).map(({ id, name }) => row(name, [id], h('input', { type: 'checkbox', id: `dial-${id}`, 'aria-label': name, checked: Boolean(valueOf(id)), onchange: event => set({ [id]: event.target.checked }) }))),
    ...(outside ? [] : words.filter(({ above }) => !above)).map(saying),
    seed && lies(seed) && row(seed.name, ['seed'], h('span', { class: 'size' }, number(seed)), five(seed)),
    outside && h('button', { type: 'button', class: 'act', onclick: () => layOut() }, icon('more'), h('span', {}, say('cards.rulers.usual')))
  ]
}

const saying = setting => row(setting.name, [setting.id], setting.kind === 'words'
  ? h('input', { type: 'text', class: 'says', id: `dial-${setting.id}`, 'aria-label': setting.name, value: String(valueOf(setting.id) ?? ''), onchange: event => set({ [setting.id]: event.target.value }) })
  : pick(setting.name, setting.options, valueOf(setting.id), value => set({ [setting.id]: value }), setting.id))

const holds = ids => ids.filter(id => id in desk.touched || id === 'model' && desk.model)

const mark = (name, ids) => holds(ids).length > 0 && h('button', { type: 'button', class: 'give-back', 'aria-label': say('desk.give_back', { name }), title: say('desk.give_back', { name }), onclick: () => giveBack(holds(ids)) }, icon('back'))

export function row(name, ids, inside, more) {
  return h('div', { class: `list ${holds(ids).length ? 'yours' : ''}`, role: 'group', 'aria-label': name }, h('span', {}, name), mark(name, ids), since(ids), more, inside)
}

/** What was turned and is not drawn yet: `{ name, was, to, by, why }`, a size as one, or nothing for `ids` that lie as they were drawn. */
function changed(ids) {
  const turned = turnedSince(drawnFromWords(top())), its = ids.filter(id => turned[id])
  if (!its.length) return null
  const all = what => ids.map(id => shown(id, turned[id] ? turned[id][what] : valueOf(id))).join(' × '), { by, why } = turned[its[0]]
  return { name: nameOf(ids[0]), was: all('was'), to: all('to'), by: by === 'person' ? '' : by, why }
}
const nameOf = id => say(`cards.dial.${SIZE.includes(id) ? 'size' : id === 'styles' ? 'strength' : id}`)
const shown = (id, value) => typeof value === 'number' ? Number(value.toFixed(3)) : Array.isArray(value) ? value.map(one => one.strength).join(', ') : id === 'model' ? desk.card.models.find(model => model.id === value)?.name ?? value : value ?? ''

/** The same for all values of the card, for a sheet whose rulers are put away. */
export function undrawnValues() {
  const names = Object.keys(turnedSince(drawnFromWords(top()))).filter(name => known(`cards.dial.${name}`) || name === 'styles')
  return [...names.some(name => SIZE.includes(name)) ? [SIZE] : [], ...names.filter(name => !SIZE.includes(name)).map(name => [name])].map(changed)
}

const reason = its => (its.by || its.why) && h('span', { class: 'why', title: its.why }, [its.by, its.why].filter(Boolean).join('  '))

/** In a row: who, what for, and what it was, before the value itself. What finds no room is left out from the end. */
function since(ids) {
  const its = changed(ids)
  return its && h('span', { class: 'since quiet' }, reason(its), its.was !== '' && h('span', {}, `${its.was} →`))
}

/** What the model can do, once somebody typed a number it cannot. */
function reach(ids) {
  const dial = dials().find(({ id, low, high }) => ids.includes(id) && (desk.brought[id] || valueOf(id) < low || valueOf(id) > high))
  return dial && h('span', { class: 'reach', role: 'status' }, say('desk.reach', dial))
}

function number(dial) {
  return h('input', { type: 'number', class: 'number', id: `dial-${dial.id}`, name: dial.id, 'aria-label': dial.name, min: String(dial.low), max: String(dial.high), step: String(dial.step), value: String(valueOf(dial.id) ?? ''), onchange: event => {
    const value = event.target.valueAsNumber
    if (Number.isNaN(value)) event.target.value = event.target.defaultValue
    else event.target.defaultValue = event.target.value = typed(dial, value)
  } })
}

/** Twelve ticks or so, each at a value one can set. */
function ticks(dial) {
  const steps = Math.round((dial.high - dial.low) / dial.step)
  return [1, 2, 4, 5, 10, 20, 50].map(every => steps / every).find(count => count <= 24 && Number.isInteger(count)) ?? 12
}

function ruler(dial) {
  const its = number(dial), facts = now => JSON.stringify({ low: dial.low, high: dial.high, now: Math.min(dial.high, Math.max(dial.low, now)), tested: dial.tested, ticks: ticks(dial) })
  const drawn = h('div', { class: 'ruler', 'data-pen': 'ruler', 'data-facts': facts(valueOf(dial.id)) }, h('input', { type: 'range', 'aria-label': dial.name, min: String(dial.low), max: String(dial.high), step: String(dial.step), value: String(valueOf(dial.id)),
    oninput: event => { its.value = event.target.value; drawn.dataset.facts = facts(Number(event.target.value)); begin([dial.id]); turn({ [dial.id]: Number(event.target.value) }, { still: true }); show() }, onchange: event => set({ [dial.id]: Number(event.target.value) }), ondblclick: () => set({ [dial.id]: dial.tested }) }))
  const turned = changed([dial.id])
  return h('div', { class: `dial ${dial.id in desk.touched ? 'yours' : ''}`, role: 'group', 'aria-label': dial.name }, h('p', {}, h('span', {}, dial.name), mark(dial.name, [dial.id]), reach([dial.id]) || five(dial), its), drawn, turned && h('p', { class: 'since quiet' }, h('span', {}, `${turned.was} → ${turned.to}`), reason(turned)))
}

function size() {
  const shape = presets().find(preset => preset.id === 'shape'), [width, height] = SIZE.map(id => number({ ...dials().find(dial => dial.id === id) }))
  return h('span', { class: 'size' }, width, '×', height, shape && pick(shape.name, { ...(!wordOf(shape) && { '': say('desk.own_values') }), ...Object.fromEntries(Object.entries(shape.options).map(([id, name]) => [id, `${name} ${Object.values(shape.stands_for[id]).join(' × ')}`])) }, wordOf(shape) ?? '', word => word && set(shape.stands_for[word]), 'shape'))
}

function pick(name, choices, value, change, id) {
  return h('span', { class: `pick ${id}` }, h('select', { id: `dial-${id}`, 'aria-label': name, onchange: event => change(event.target.value) }, ...Object.entries(choices).map(([choice, words]) => h('option', { value: choice, selected: choice === value }, words))), icon('more'))
}

const five = dial => !desk.card.page && top()?.state === 'done' && top().card === desk.card.id && desk.card.gives !== 'drafts' &&
  h('button', { type: 'button', class: 'five', disabled: !canTry(), 'aria-label': `${dial.name}: ${say('desk.try_five')}`, onclick: () => tryFive(dial.id) }, say('desk.try_five'))
