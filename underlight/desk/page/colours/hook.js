import { say } from '../server.js'
import { desk, nameOf, pictureAt } from '../state.js'
import { act, sendOrKeep } from '../actions.js'
import { cardOf, hold } from '../taking.js'
import { begun, made } from '../begun.js'
import { colours } from './colours.js'

const FLATS = 'flat_colours', LOOKED_AT = 16
/** The picture whose colours a drawing is to get, by sheet, until it was used. */
const chosen = new Map()

async function laid(file) {
  const form = new FormData()
  form.append('image', file, file.name || 'picture.png')
  form.append('subfolder', 'underlight')
  const answer = await fetch('/upload/image', { method: 'POST', body: form }).catch(() => null)
  if (!answer?.ok) return null
  const { name, subfolder } = await answer.json()
  return { ref: `${subfolder}/${name}`, address: address(`${subfolder}/${name}`) }
}

/** Where a file lies that ComfyUI knows by this name: in its input folder, or in the other with [output] behind it. */
function address(ref) {
  const [, path, type] = ref.match(/^(.*?)(?: \[(input|output)\])?$/)
  return `/view?${new URLSearchParams({ type: type ?? 'input', subfolder: path.split('/').slice(0, -1).join('/'), filename: path.split('/').at(-1) })}`
}

function otherPicture(version, sheet) {
  const used = version.settings?.like
  const mine = desk.sheets.filter(one => one.id !== sheet && one.picture && one.file).slice(0, LOOKED_AT).map(one => ({ ref: one.id, address: pictureAt(nameOf(one.id, one.picture), one.file, 320), title: one.title }))
  return {
    mine, lay: laid, chosen: chosen.get(sheet) ?? (used ? { ref: used, address: address(used) } : null), done: version.card === FLATS && Boolean(used), ground: Boolean(version.settings?.ground),
    chose: one => chosen.set(sheet, one),
    async go(like, ground) {
      const back = desk.entry
      await sendOrKeep('draw', { idea: '', card: FLATS, model: 'picture', sheet, settings: { like, ground } })
      if (!desk.trouble) desk.hand = back
    }
  }
}

export function coloursOver(version) {
  const sheet = desk.sheet.id, name = nameOf(sheet, version.id) + version.picture
  return colours({
    begun: begun('coloursOn', name), shape: version.width / version.height, name: cardOf('coloursOn').name, say,
    away: () => hold('coloursOn', ''), like: desk.entry === 'colours_from' ? otherPicture(version, sheet) : null,
    idea: version.card === FLATS && version.choice === 'words' ? version.idea : '', strength: desk.depth === 'first' ? null : version.settings.strength ?? 1,
    open: () => act('open_colours', { sheet, version: version.id }),
    close: line => act('open_colours', { sheet, version: version.id, close: line }),
    async keep(changed) {
      if (await act('colour_areas', { sheet, version: version.id, colours: changed })) { made('coloursOn', name); hold('coloursOn', '') }
    },
    words: ({ idea, strength, palette }) => sendOrKeep('draw', { idea, card: FLATS, model: 'words', sheet, settings: { ...strength !== null && { strength }, ...(palette && { palette }) } })
  })
}
