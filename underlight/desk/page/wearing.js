import { h } from './dom.js'
import { known, say } from './server.js'
import { desk, drawnFromWords, show, top, turnedSince } from './state.js'
import { turn } from './live.js'
import { lift } from './actions.js'
import { icon } from './icons.js'
import { openDrawers } from './drawers/drawers.js'
import { packs } from './packs.js'

const worn = name => desk.touched[name] ?? turnedSince(drawnFromWords(top()))[name]?.to ?? drawnFromWords(top())?.settings[name]

const fileName = path => path.split(/[\\/]/).at(-1).replace(/\.[^.]+$/, '')

const titleOf = style => known(`models.for.${style.name}`) ? say(`models.for.${style.name}`) : fileName(style.name)

/** What the picture wears besides the settings of its card. Whoever looks for a style is the one who wants to teach one. */
export function wears() {
  if (!desk.offers.has('open_drawer')) return []
  const teach = desk.offers.has('open_training') && h('a', { class: 'five', href: '/underlight/training/' }, say('desk.teach'))
  return [['style', 'styles', (worn('styles') ?? []).map(titleOf)], ['base', 'base', [worn('base')].filter(Boolean).map(fileName)]]
    .filter(([on, , names]) => names.length || on === 'style')
    .map(([on, setting, names]) => h('div', { class: `list wears ${setting in desk.touched ? 'yours' : ''}` },
      h('span', {}, say(`drawers.${on}`)), on === 'style' && teach, h('button', { type: 'button', class: 'act', onclick: () => drawers(on) }, icon('more'), h('span', {}, names.join(', ') || say('desk.none')))))
}

function change(settings, model) {
  desk.touched = { ...desk.touched, ...settings }
  if (model) desk.model = model
  desk.unsent = desk.turning = true
  turn({ ...settings, ...model && { model } })
  show()
}

export const drawers = (on, said = '') => openDrawers({
  on, said, packs, sheet: desk.sheet?.id, model: desk.model, styles: worn('styles') ?? [],
  wear: styles => change({ styles }),
  drawWith: ({ model, base, styles = [] }) => change({ base, styles }, model),
  lay: ({ sheet }) => lift(sheet)
})
