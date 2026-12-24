import { say } from '../server.js'

/** The LoRAs under the base model each was made for. First those of the model in hand, then the largest groups, then those nobody knows it of, and last what is no style. */
export function byBase(items, hand) {
  const groups = new Map()
  for (const item of items) {
    const made = item.state === 'fits' ? hand.name : item.needs || item.made_for
    const group = item.helper ? say('drawers.group.helper') : made || say('drawers.group.unknown')
    const rank = item.helper ? 3 : !made ? 2 : item.state === 'fits' ? 0 : 1
    if (!groups.has(group)) groups.set(group, { rank, its: [] })
    groups.get(group).its.push({ ...item, group })
  }
  return [...groups.values()].sort((one, other) => one.rank - other.rank || other.its.length - one.its.length).flatMap(({ its }) => its.toSorted((one, other) => !one.face - !other.face))
}
