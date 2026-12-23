import { $, h } from '../dom.js'
import { act, sendOrKeep } from '../actions.js'
import { say, spoken } from '../server.js'
import { desk, show } from '../state.js'
import { saving } from './saving.js'

const here = (version, name) => name + version.picture

export const saveButton = (version, name) => h('button', { type: 'button', id: 'save-it', onclick: () => put(here(version, name)) }, say('desk.save'))

async function put(on) {
  desk.savingOn = on
  show()
  await null
  on ? $('table').scrollIntoView({ block: 'start' }) : $('save-it')?.focus()
}

export function savingOver(version, picture) {
  const which = { sheet: desk.sheet.id, version: version.id }
  return saving({
    picture, ratio: version.width / version.height || 1, say, language: spoken(), away: () => put(''),
    look: given => act('show_save', { ...which, place: given.place, ...given.at && { at: given.at } }),
    keep: given => act('save_as', { ...which, ...given }),
    reveal: file => act('show_saved', { file }),
    enlarge: card => sendOrKeep('draw', { idea: version.idea, card, sheet: desk.sheet.id })
  })
}
