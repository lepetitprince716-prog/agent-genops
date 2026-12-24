import { desk, nameOf } from '../state.js'
import { act, lay } from '../actions.js'
import { layAt } from '../brothers.js'

export function toFeed() {
  Object.assign(desk, { under: '', hand: '', next: '', open: '', turning: false, connecting: false, stage: null, trouble: null, unsent: false })
  lay(null)
}

/** One picture of a press comes to lie on the table alone, with its sheet around it. */
export async function openFrom({ sheet, version }, number) {
  const paper = await act('put_on_top', { sheet, version })
  if (!paper) return false
  layAt(nameOf(sheet, version), number)
  desk.heard[sheet] = paper
  lay(paper)
  setTimeout(() => document.querySelector('.one .whole')?.focus({ preventScroll: true, focusVisible: false }))
  return true
}
