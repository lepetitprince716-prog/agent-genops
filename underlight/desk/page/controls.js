import { composes, h } from './dom.js'
import { say } from './server.js'
import { desk, drawnFromWords, top, turnedSince } from './state.js'
import { nameOfDial, said, set, valueOf } from './dials.js'
import { fileName } from './names.js'

const SIZE = ['width', 'height']
const made = new Map()

/** What one writes on a card itself, such as the title of a poster or what should not be there. Each keeps its field while the rest changes. */
export function writings() {
  const wanted = said().filter(setting => setting.kind === 'words')
  for (const id of made.keys()) if (!wanted.some(setting => setting.id === id)) made.delete(id)
  return wanted.map(({ id, name }) => {
    if (!made.has(id)) made.set(id, h('label', { class: 'writes' }, h('span', { class: 'quiet' }), h('textarea', { id: `dial-${id}`, rows: 1, spellcheck: false, onchange: event => set({ [id]: event.target.value }), onkeydown: event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); event.target.blur() } } })))
    const row = made.get(id), [label, field] = row.children, value = String(valueOf(id) ?? '')
    label.textContent = name
    row.classList.toggle('yours', id in desk.touched)
    if (document.activeElement !== field && field.value !== value) field.value = value
    return row
  })
}

/** What was turned and is not drawn yet: `{ name, was, to, by, why }`, a size as one, or nothing for `ids` that lie as they were drawn. */
function changed(ids) {
  const turned = turnedSince(drawnFromWords(top())), its = ids.filter(id => turned[id])
  if (!its.length) return null
  const all = what => ids.map(id => shown(id, turned[id] ? turned[id][what] : valueOf(id))).join(' × '), { by, why } = turned[its[0]]
  return { name: nameOf(ids[0]), was: all('was'), to: all('to'), by: by === 'person' ? '' : by, why }
}
/** A LoRA is called by its file. */
const briefly = name => { const its = [...fileName(name)]; return its.length > 24 ? `${its.slice(0, 23).join('')}…` : its.join('') }
const nameOf = id => id === 'styles' ? 'LoRA' : nameOfDial(SIZE.includes(id) ? 'size' : id)
const shown = (id, value) => id === 'styles' ? value?.length ? value.map(({ name, strength }) => `${briefly(name)} ${strength}`).join(', ') : say('desk.none') : typeof value === 'boolean' ? '' : typeof value === 'number' ? Number(value.toFixed(3)) : id === 'model' ? desk.card.models.find(model => model.id === value)?.name ?? value : value ?? ''

/** The same for all values of the card, for a sheet whose rulers are put away. Which model draws and which styles it wears stands there by itself. */
export function undrawnValues() {
  const turned = turnedSince(drawnFromWords(top())), namesOf = styles => (styles ?? []).map(({ name }) => name)
  // one that was only put on is named beside it already, one that goes would be missed
  const onlyMore = ({ was, to }) => namesOf(to).length > namesOf(was).length && namesOf(was).every(name => namesOf(to).includes(name))
  const names = Object.keys(turned).filter(name => name === 'styles' ? !onlyMore(turned.styles) : !['model', 'base'].includes(name) && nameOfDial(name))
  return [...names.some(name => SIZE.includes(name)) ? [SIZE] : [], ...names.filter(name => !SIZE.includes(name)).map(name => [name])].map(changed)
}
