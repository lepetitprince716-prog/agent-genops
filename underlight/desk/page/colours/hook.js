import { say } from '../server.js'
import { desk } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { hold } from '../taking.js'
import { colours } from './colours.js'

const FLATS = 'flat_colours'

export function coloursOver(version) {
  const sheet = desk.sheet.id
  return colours({
    name: sheet + version.picture, shape: version.width / version.height, say,
    away: () => hold('coloursOn', ''),
    idea: version.card === FLATS && version.choice === 'words' ? version.idea : '', strength: desk.depth === 'first' ? null : version.settings.strength ?? 1,
    open: () => act('open_colours', { sheet, version: version.id }),
    close: line => act('open_colours', { sheet, version: version.id, close: line }),
    async keep(changed) {
      if (await act('colour_areas', { sheet, version: version.id, colours: changed })) hold('coloursOn', '')
    },
    words: ({ idea, strength, palette }) => sendOrKeep('draw', { idea, card: FLATS, model: 'words', sheet, settings: { ...strength !== null && { strength }, ...(palette && { palette }) } })
  })
}
