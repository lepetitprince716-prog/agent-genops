import { current, fields } from './sheet.js'

const NAMES = ['x', 'y', 'front', 'strength', 'warm', 'hard'], SECOND = 'second_'
const rowsOf = place => NAMES.map(name => (place ? SECOND : '') + name)
const isLit = () => Boolean(current()?.recipe.bind?.[`${SECOND}strength`]) && rowsOf(0).every(name => fields(name).length)
const read = place => Object.fromEntries(rowsOf(place).map((row, at) => [NAMES[at], fields(row)[0].value]))

/** The rows the lamps have on the sheet, one for each number. */
export const lampRows = () => isLit() ? [...rowsOf(0), ...rowsOf(1)] : []

/** The lamps as every other door keeps them, or null on a sheet without any. The second one is out while it has no strength. */
export function lampsHere() {
  if (!isLit()) return null
  const [first, second] = [read(0), read(1)]
  return second.strength > 0 ? [first, second] : [first]
}

/** What each row gets for these lamps. Where a lamp that is out hangs does not matter, so its other rows stay. */
export const inRows = lamps => Object.fromEntries([0, 1].flatMap(place => lamps[place] ? rowsOf(place).map((row, at) => [row, lamps[place][NAMES[at]]]) : [[`${SECOND}strength`, 0]]))
