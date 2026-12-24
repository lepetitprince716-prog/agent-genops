import { h } from './dom.js'
import { say } from './server.js'
import { desk, drawnFromWords, show, top, turnedSince } from './state.js'
import { turn } from './live.js'
import { differs } from './dials.js'
import { fileName } from './names.js'
import { lift } from './actions.js'
import { icon } from './icons.js'
import { openDrawers } from './drawers/drawers.js'
import { packs } from './packs.js'

const worn = name => desk.touched[name] ?? turnedSince(drawnFromWords(top()))[name]?.to ?? drawnFromWords(top())?.settings[name]

let base = null
/** The base model somebody chose instead of the card's own. The styles are rulers. */
export function wornBase() {
  const name = worn('base')
  if (!name || !desk.offers.has('open_drawer')) return []
  base ??= h('button', { type: 'button', class: 'act', onclick: () => drawers('base') }, icon('more'), h('span'))
  base.lastChild.textContent = `${say('drawers.base')}  ${fileName(name)}`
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

export const drawers = (on, said = '') => openDrawers({
  on, said, packs, sheet: desk.sheet?.id, model: desk.model, styles: worn('styles') ?? [],
  wear: styles => change({ styles }),
  drawWith: ({ model, base, styles = [] }) => change({ base, styles }, model),
  lay: ({ sheet }) => lift(sheet)
})
