import { h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, show } from '../state.js'
import { layRows, place, unfold } from '../batch/rows.js'
import { onSlip } from '../feed/set.js'
import { icon } from '../icons.js'
import { newest } from '../feed/feed.js'
import { canKeep, keptSets } from './server_side.js'
import { stageKey } from '../asking/asking.js'
import { tuning, tuneAct, tunedKey } from './tuning.js'
import { nowSet, sets, setsKey } from './sets.js'

const isSetting = ({ names }) => !names.includes('styles') && !names.includes('model') && !names.includes('base')
/** What stands beside the word on the slip: the set that lies there, or what was changed. */
export const changed = () => nowSet() ? [nowSet().name] : onSlip().filter(isSetting).map(({ words }) => words)

let more = false
const sheet = h('div', { class: 'menu-rows' })
export const menu = {
  wide: 430,
  opens() {},
  key: () => [spoken(), canKeep(), setsKey(), stageKey('tune'), tunedKey()],
  make: () => [canKeep() && sets(keptSets()), sheet, tuning()],
  after() {
    if (place.parentElement !== sheet) sheet.append(place)
    place.hidden = false
    layRows()
  },
  foot: () => [tuneAct(), h('button', { type: 'button', class: 'act menu-more', 'aria-expanded': String(more), onclick: () => { more = unfold(!more); show() } }, h('span', {}, say(more ? 'menus.less' : 'menus.more')), icon('more'))],
  footKey: () => [more, stageKey('tune'), Boolean(newest())]
}
