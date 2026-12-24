import { desk, filmOf, isBare, isLettered, isWall, top } from '../state.js'
import { toolOn } from '../hand.js'
import { solidOf } from '../turntable/mount.js'
import { isOver } from '../moved/moved.js'
import { isStill } from '../cast/cast.js'
import { isLarger } from '../finish/larger.js'
import { isGrown } from '../beyond/beyond.js'
import { isApart } from '../apart/lying.js'
import { isOwn } from '../own.js'
import { isYours } from '../outside.js'
import { isStrip } from '../rulers.js'
import { isBatch, openedIn } from '../brothers.js'

/** A picture that says nothing of its own below it and lies there by itself. */
const isPlain = version => Boolean(version.card) && version.state === 'done' && Boolean(version.picture) && !isOwn(version) && !isWall(version) && !filmOf(version) && !solidOf(version) && !isBare(version) && !isLettered(version) && !isOver(version) && !isStill(version) && !isLarger(version) && !isGrown(version) && !isApart(version)

/** Whether the table lies in two sheets of one height: one picture at the left, what can be made of it at the right. A tool, an open envelope or a card in the hand has the table to itself. */
export function laysOut() {
  if (!desk.opened || desk.firstStart || desk.open || desk.connecting || desk.hand || desk.bringing || desk.stage || toolOn()) return false
  const version = top()
  if (!version || isYours(version) || isStrip(version)) return false
  if (isBatch(version)) return Boolean(openedIn(version)) || version.state === 'done'
  return isPlain(version)
}
