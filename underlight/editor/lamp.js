import { follow, moment } from './moment.js'
import { sheetAt, sheets, standing } from './table.js'

let last = ''

/** One sheet is lit: where the work is, else the finished picture, else where one writes. */
function light() {
  const all = sheets(), { phase, at } = moment(), by = role => all.find(sheet => sheet.role === role)
  if (phase !== 'drawing') last = ''
  else if (at) last = at
  const lit = (phase === 'drawing' && sheetAt(last)) || by(phase === 'done' ? 'gives' : 'writes') || all[0]
  for (const { node, element } of all) element?.toggleAttribute('data-ul-lit', node === lit.node)
}

standing(light)
follow(light)
