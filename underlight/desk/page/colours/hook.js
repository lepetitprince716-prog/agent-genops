import { $, h } from '../dom.js'
import { say } from '../server.js'
import { desk, show } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { colours } from './colours.js'

const FLATS = 'flat_colours'

/** The same drawing for other programs: see-through, in layers, as strokes. */
export const moreFiles = version => version.pieces.filter(piece => piece.kind === 'other').map(({ file }) => {
  const [, folder, name] = file.match(/^(?:(.*)\/)?([^/]+)$/)
  return h('a', { class: 'button', href: `/view?${new URLSearchParams({ filename: name, subfolder: folder ?? '', type: 'output' })}`, download: name }, name.endsWith('.clear.png') ? say('colours.clear') : name.split('.').at(-1).toUpperCase())
})

function holdColours(on) {
  desk.coloursOn = on
  show()
}

export function coloursOver(version) {
  const sheet = desk.sheet.id
  return colours({
    name: sheet + version.picture, shape: version.width / version.height, say,
    away: () => holdColours(''),
    idea: version.card === FLATS && version.choice === 'words' ? version.idea : '', strength: desk.depth === 'first' ? null : version.settings.strength ?? 1,
    open: () => act('open_colours', { sheet, version: version.id }),
    close: line => act('open_colours', { sheet, version: version.id, close: line }),
    async keep(changed) {
      if (await act('colour_areas', { sheet, version: version.id, colours: changed })) holdColours('')
    },
    words: ({ idea, strength, palette }) => sendOrKeep('draw', { idea, card: FLATS, model: 'words', sheet, settings: { ...strength !== null && { strength }, ...(palette && { palette }) } })
  })
}
