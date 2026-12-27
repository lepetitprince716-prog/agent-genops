import { h } from './dom.js'
import { ask, say, spoken } from './server.js'
import { desk, drawnFromWords, model, show, top, turnedSince } from './state.js'
import { turn } from './live.js'
import { differs } from './dials.js'
import { fileName } from './names.js'
import { lift } from './actions.js'
import { icon } from './icons.js'
import { openDrawers } from './drawers/drawers.js'
import { packs } from './packs.js'
import { pages } from './shelves/shelves.js'

const worn = name => desk.touched[name] ?? turnedSince(drawnFromWords(top()))[name]?.to ?? drawnFromWords(top())?.settings[name]

const titles = new Map()
/** The name the shelf has for a file. Until it is told, the file's own. */
export function titleOf(file) {
  const key = `${spoken()} ${file}`
  if (!titles.has(key)) {
    titles.set(key, fileName(file).replaceAll('_', ' '))
    ask('about_thing', { id: file }).then(({ ok, result }) => { if (ok) { titles.set(key, result.name); show() } }) // eslint-disable-line own/heard -- the name of the file stands there
  }
  return titles.get(key)
}

/** What draws now: the model and the styles, each with its shelf, whether the person set it, and else who did. */
export function drawsWith() {
  if (!desk.card || desk.card.page || !desk.offers.has('open_drawer')) return []
  const turned = turnedSince(drawnFromWords(top())), base = worn('base'), styles = worn('styles') ?? [], choice = desk.card.models.find(({ id }) => id === model())
  if (!choice?.called) return []
  const setBy = (mine, ...names) => ({ mine, by: mine ? '' : names.map(name => turned[name]).find(its => its && !its.held && its.by !== 'person')?.by ?? '' })
  return [
    { on: 'base', name: base ? titleOf(base) : choice.called, ...setBy(Boolean(desk.model || desk.touched.base), 'base', 'model') },
    { on: 'style', name: styles.length ? `${titleOf(styles[0].name)}${styles.length > 1 ? ` +${styles.length - 1}` : ''}` : say('desk.no_style'), ...setBy('styles' in desk.touched, 'styles') }
  ]
}

/** Each opens exactly its shelf. */
export function drawsWithActs() {
  const both = drawsWith().map(({ on, name, mine, by }) => {
    const words = by ? `${by}${say('knobs.colon')}${name}` : name
    return h('button', { type: 'button', class: 'act draws', title: words, 'aria-label': `${say(`drawers.${on}`)}${say('knobs.colon')}${words}`, onclick: () => drawers(on) }, h('span', { class: mine ? 'mine' : '' }, words), icon('more'))
  })
  return both.length > 0 && h('div', { class: 'with' }, ...both)
}

let base = null
/** The model above the values. The styles are rulers there. */
export function modelRow() {
  const [its] = drawsWith()
  if (!its) return []
  base ??= h('button', { type: 'button', class: 'act draws', onclick: () => drawers('base') }, h('span', { class: 'quiet' }), h('span'), icon('more'))
  const [what, name] = base.children
  what.textContent = say('drawers.base')
  name.textContent = its.name
  name.className = its.mine ? 'mine' : ''
  return [base]
}

function change(settings, model) {
  desk.touched = { ...desk.touched, ...settings }
  if (model) desk.model = model
  // what was put on and taken off again before anything was drawn leaves no trace
  if (!desk.touched.styles?.length && !drawnFromWords(top())?.settings.styles?.length) delete desk.touched.styles
  desk.turning = true
  desk.unsent = differs()
  turn({ ...settings, ...model && { model } })
  show()
}

/** Our name for a file may be another one from now on. */
export const renamed = () => { titles.clear(); show() }

export const drawWith = ({ model, base, styles = [] }) => change({ base, styles }, model)

export const drawers = (on, said = '') => openDrawers({
  on, said, alone: pages[on]?.() ?? { title: say(`drawers.${on}`) }, packs, sheet: desk.sheet?.id, card: desk.card?.id, model: desk.model, styles: worn('styles') ?? [],
  wear: styles => change({ styles }),
  drawWith,
  lay: ({ sheet }) => lift(sheet)
})
