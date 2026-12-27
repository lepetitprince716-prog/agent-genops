import { h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, show } from '../state.js'
import { anyBusy, layRows, place, unfold } from '../batch/rows.js'
import { onSlip, ratioOf } from '../feed/set.js'
import { valueOf } from '../dials.js'
import { qualityNow } from '../batch/values.js'
import { icon } from '../icons.js'
import { newest } from '../feed/feed.js'
import { canKeep, keptSets } from './server_side.js'
import { stageKey } from '../asking/asking.js'
import { tuning, tuneAct, tunedKey } from './tuning.js'
import { nowCalled, nowSet, sets, setsKey } from './sets.js'

const ELSEWHERE = ['styles', 'model', 'base', 'quality', 'width']
/** What the next press is made with, on the slip: the set that lies there, else the quality and the shape. */
export const name = () => nowCalled() || [qualityNow()?.name, ratioOf(valueOf('width'), valueOf('height'))].filter(Boolean).join(' ') || say('feed.settings')
/** What else was turned by hand. */
export const changed = () => nowSet() ? [] : onSlip().filter(({ names }) => !names.some(name => ELSEWHERE.includes(name))).map(({ words }) => words)

let more = false, told = null
const sheet = h('div', { class: 'menu-rows' })
export const menu = {
  wide: 384,
  opens() { told = desk.tuned },
  busy: anyBusy,
  key: () => [spoken(), canKeep(), setsKey(), stageKey('tune'), tunedKey()],
  make: () => [canKeep() && sets(keptSets()), sheet, tuning()],
  after() {
    if (place.parentElement !== sheet) sheet.append(place)
    place.hidden = false
    layRows()
    if (told !== desk.tuned) sheet.nextElementSibling?.scrollIntoView({ block: 'nearest' })
    told = desk.tuned
  },
  foot: () => [tuneAct(), h('button', { type: 'button', class: 'act menu-more', 'aria-expanded': String(more), onclick: () => { more = unfold(!more); show() } }, h('span', {}, say(more ? 'menus.less' : 'menus.more')), icon('more'))],
  footKey: () => [more, stageKey('tune'), Boolean(newest())]
}
