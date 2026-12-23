import { say } from '../server.js'
import { desk, nameOf, pictureAt } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { hold } from '../taking.js'
import { colours } from './colours.js'

const FLATS = 'flat_colours', MINE = 6
/** The picture whose colours a drawing is to get, by sheet, until it was used. */
const chosen = new Map()

async function laid(file) {
  const form = new FormData()
  form.append('image', file, file.name || 'picture.png')
  form.append('subfolder', 'underlight')
  const answer = await fetch('/upload/image', { method: 'POST', body: form }).catch(() => null)
  if (!answer?.ok) return null
  const { name, subfolder } = await answer.json()
  return { ref: `${subfolder}/${name}`, address: input(`${subfolder}/${name}`) }
}

const input = ref => `/view?${new URLSearchParams({ type: 'input', subfolder: ref.split('/').slice(0, -1).join('/'), filename: ref.split('/').at(-1) })}`

function otherPicture(version, sheet) {
  const mine = desk.sheets.filter(one => one.id !== sheet && one.picture && one.file).slice(0, MINE).map(one => ({ ref: one.id, address: pictureAt(nameOf(one.id, one.picture), one.file, 320), title: one.title }))
  return {
    mine, lay: laid, chosen: chosen.get(sheet) ?? null, done: version.card === FLATS && Boolean(version.settings.like),
    chose: one => chosen.set(sheet, one),
    async go(like) {
      const back = desk.entry
      await sendOrKeep('draw', { idea: '', card: FLATS, model: 'picture', sheet, settings: { like } })
      if (!desk.trouble) desk.hand = back
    }
  }
}

export function coloursOver(version) {
  const sheet = desk.sheet.id
  return colours({
    name: sheet + version.picture, shape: version.width / version.height, say,
    away: () => hold('coloursOn', ''), like: desk.entry === 'colours_from' ? otherPicture(version, sheet) : null,
    idea: version.card === FLATS && version.choice === 'words' ? version.idea : '', strength: desk.depth === 'first' ? null : version.settings.strength ?? 1,
    open: () => act('open_colours', { sheet, version: version.id }),
    close: line => act('open_colours', { sheet, version: version.id, close: line }),
    async keep(changed) {
      if (await act('colour_areas', { sheet, version: version.id, colours: changed })) hold('coloursOn', '')
    },
    words: ({ idea, strength, palette }) => sendOrKeep('draw', { idea, card: FLATS, model: 'words', sheet, settings: { ...strength !== null && { strength }, ...(palette && { palette }) } })
  })
}
