import { h } from '../dom.js'
import { say, size, spoken } from '../server.js'
import { desk, model } from '../state.js'
import { set, valueOf } from '../dials.js'
import { drawers, titleOf } from '../wearing.js'
import { about } from '../batch/rows.js'
import { act } from '../sign.js'
import { face, inOrder, laid, row } from './row.js'
import { listed, loved } from './server_side.js'

const chosen = () => desk.card.models.find(({ id }) => id === model())
export const name = () => valueOf('base') ? titleOf(valueOf('base')) : chosen()?.called ?? chosen()?.name ?? ''

const SPACES = '\u2002'
/** Our models that lie on this computer, and the person's own files that one of our ways can draw with. */
function all() {
  const base = valueOf('base'), ours = desk.card.models.filter(one => !one.fetch || one.begun || one.id === model())
  const own = (listed('base', {})?.items ?? []).filter(one => one.file === base || one.way === 'same_kind' && !desk.card.models.some(({ loads }) => loads && loads === one.belongs))
  return [
    ...ours.map(one => ({ id: one.id, name: one.called ?? one.name, line: [one.good_for, one.fetch ? say('menus.lacks', { size: size(one.fetch) }) : about(one.seconds)].filter(Boolean).join(SPACES), picture: () => face((listed('base', {})?.items ?? []).find(({ belongs }) => belongs && belongs === one.loads)), on: !base && one.id === model(), take: () => set(base ? { base: '' } : {}, one.id) })),
    ...own.map(one => ({ id: one.file, name: one.name, line: one.kind, picture: () => face(one), on: one.file === base, take: () => set({ base: one.file }, one.choice || desk.model) }))
  ]
}

let order = null
export const menu = {
  wide: 372,
  opens() { order = null },
  key: () => [spoken(), all().map(({ picture, take, ...told }) => told), loved.base, Boolean(listed('base', {}))],
  make(close) {
    const its = inOrder('base', all(), [], order)
    order = its.order
    return laid(its, one => row({ kind: 'base', ...one, picture: one.picture(), take: () => { one.take(); close() } }))
  },
  foot: close => [desk.offers.has('open_drawer') && act('shelves', say('menus.manage.base'), { onclick: () => { close(); drawers('base') } })]
}
