import { h } from './dom.js'
import { known, say } from './server.js'
import { desk, drawnFromWords, show, top } from './state.js'
import { lift } from './actions.js'
import { openDrawers } from './drawers/drawers.js'
import { packs } from './packs.js'

const worn = name => desk.touched[name] ?? drawnFromWords(top())?.settings[name]

const fileName = path => path.split(/[\\/]/).at(-1).replace(/\.[^.]+$/, '')

const titleOf = style => known(`models.for.${style.name}`) ? say(`models.for.${style.name}`) : fileName(style.name)

/** What the picture wears besides the settings of its card, only while it wears something. */
export function wears() {
  return [['style', 'styles', (worn('styles') ?? []).map(titleOf)], ['base', 'base', [worn('base')].filter(Boolean).map(fileName)]]
    .filter(([, , names]) => names.length && desk.offers.has('open_drawer'))
    .map(([on, setting, names]) => h('div', { class: `row wears ${setting in desk.touched ? 'yours' : ''}` },
      h('span', {}, say(`drawers.${on}`)), h('button', { type: 'button', onclick: () => drawers(on) }, names.join('\n'))))
}

function change(settings, model) {
  desk.touched = { ...desk.touched, ...settings }
  if (model) desk.model = model
  desk.unsent = true
  show()
  queueMicrotask(() => document.querySelector('.wears')?.scrollIntoView({ block: 'nearest' }))
}

export const drawers = (on, said = '') => openDrawers({
  on, said, packs, sheet: desk.sheet?.id, model: desk.model, styles: worn('styles') ?? [],
  wear: styles => change({ styles }),
  drawWith: ({ model, base, styles = [] }) => change({ base, styles }, model),
  lay: ({ sheet }) => lift(sheet)
})
