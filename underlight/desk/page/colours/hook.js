import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, show } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { colours } from './colours.js'

const FLATS = 'flat_colours', LINES = 'picture_to_lines'
const clear = version => version.pieces.findIndex(piece => piece.file.endsWith('.clear.png'))

/** What lies under the colours: a drawing has its marks beside it, with nothing behind them. */
export function drawingTools(version, name) {
  if (clear(version) < 0) return desk.linesOn === name ? ['drawn', 'photo'].map(kind => h('button', { type: 'button', class: 'main', onclick: () => makeLines(version, kind) }, say(`colours.lines.${kind}`)))
    : [desk.offers.has('colour_areas') && h('button', { type: 'button', onclick: () => { desk.linesOn = name; show() } }, say('colours.lines'))]
  return [h('button', { type: 'button', id: 'open-colours', onclick: () => holdColours(name + version.picture) }, say(version.card === FLATS ? 'colours.change' : 'colours.open'))]
}

/** The same drawing for other programs: see-through, in layers, as strokes. */
export const moreFiles = version => version.pieces.filter(piece => piece.kind === 'other').map(({ file }) => {
  const [, folder, name] = file.match(/^(?:(.*)\/)?([^/]+)$/)
  return h('a', { class: 'button', href: `/view?${new URLSearchParams({ filename: name, subfolder: folder ?? '', type: 'output' })}`, download: name }, name.endsWith('.clear.png') ? say('colours.clear') : name.split('.').at(-1).toUpperCase())
})

const makeLines = (version, model) => sendOrKeep('draw', { idea: version.idea || desk.sheet.title, card: LINES, model, sheet: desk.sheet.id, settings: { picture: version.id } })

async function holdColours(on) {
  desk.coloursOn = on
  show()
  await null
  const place = on ? document.querySelector('.coloured .on-top > *')?.shadowRoot.querySelector('.stage') : document.getElementById('open-colours')
  place?.focus({ preventScroll: true })
}

export function coloursOver(version) {
  const sheet = desk.sheet.id
  return colours({
    shape: version.width / version.height, say, away: () => holdColours(''),
    idea: version.card === FLATS && version.choice === 'words' ? version.idea : '', strength: version.settings.strength,
    open: () => act('open_colours', { sheet, version: version.id }),
    async keep(changed) {
      if (await act('colour_areas', { sheet, version: version.id, colours: changed })) holdColours('')
    },
    words: ({ idea, strength, palette }) => sendOrKeep('draw', { idea, card: FLATS, model: 'words', sheet, settings: { strength, ...(palette && { palette }) } })
  })
}
