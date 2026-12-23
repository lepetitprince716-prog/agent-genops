import { act, sendOrKeep } from '../actions.js'
import { say, spoken } from '../server.js'
import { desk, show } from '../state.js'
import { saving } from './saving.js'

function put(on) {
  desk.savingOn = on
  show()
}

export function savingOver(version, picture) {
  const which = { sheet: desk.sheet.id, version: version.id }
  return saving({
    picture, ratio: version.width / version.height || 1, say, language: spoken(), away: () => put(''), printing: desk.entry === 'to_print',
    look: given => act('show_save', { ...which, place: given.place, ...given.at && { at: given.at } }),
    keep: given => act('save_as', { ...which, ...given }),
    reveal: file => act('show_saved', { file }),
    async enlarge(card) {
      const back = desk.entry
      await sendOrKeep('draw', { idea: version.idea, card, sheet: desk.sheet.id, settings: { picture: version.id } })
      if (back && !desk.trouble) desk.hand = back
    }
  })
}
