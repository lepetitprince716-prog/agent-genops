import { carries } from '../dom.js'
import { desk, nameOf, top } from '../state.js'
import { act, lay } from '../actions.js'
import { layAt, openedIn } from '../brothers.js'

const large = () => document.querySelector('.one .whole img')

/** Where a picture lies in the feed that has just come back, or null when it is not in sight there. */
let placeOf = () => null
export const findsWith = how => { placeOf = how }

export function toFeed() {
  const version = top(), name = version && nameOf(desk.sheet.id, version.id), number = version && openedIn(version) || 1
  carries(name && large(), () => placeOf(name, number))
  Object.assign(desk, { under: '', hand: '', next: '', open: '', turning: false, connecting: false, stage: null, trouble: null, unsent: false })
  lay(null)
  carries(null)
}

/** One picture of a press comes to lie on the table alone, with its sheet around it. `from` is the small one that was pressed. */
export async function openFrom({ sheet, version }, number, from = placeOf(nameOf(sheet, version), number)) {
  const paper = await act('put_on_top', { sheet, version })
  if (!paper) return false
  layAt(nameOf(sheet, version), number)
  desk.heard[sheet] = paper
  carries(from, large)
  lay(paper)
  carries(null)
  setTimeout(() => document.querySelector('.one .whole')?.focus({ preventScroll: true, focusVisible: false }))
  return true
}
