import { h } from '../dom.js'
import { canBeRead, say, spoken } from '../server.js'
import { desk, followTop, nameOf, pictureAt, show } from '../state.js'
import { act, lay } from '../actions.js'
import { widest } from '../table.js'
import { isWallpaper, layDown as layBehind } from '../themes/chooser.js'

/** A file from outside becomes a sheet: dropped anywhere, pasted, or chosen with the button. */
const TAKEN = '.png,.jpg,.jpeg,.webp,.tif,.tiff,.psd,.bmp,.json,.mp4,.mov,.m4v,.webm,.mkv'
const chosen = h('input', { type: 'file', accept: TAKEN, hidden: true, onchange: () => { bring(chosen.files[0]); chosen.value = '' } })
const sign = h('p', { class: 'dropping', role: 'status', hidden: true })
document.body.append(chosen, sign)

let deep = 0

/** Where only some parts of the pack are, a picture comes as it is. */
const way = () => ['bring_drawing', 'bring_picture'].find(one => desk.offers.has(one))

/** It lies on the table at once, from the person's own file. The copy, and the paper lifted out of a photo, come behind it. */
async function bring(file) {
  if (!file || desk.bringing || desk.closed || await desk.speaks?.bring?.(file) || await desk.outside?.bring(file) || await desk.workflows?.bring(file)) return
  const title = file.name.replace(/\.\w+$/, ''), address = URL.createObjectURL(file)
  Object.assign(desk, { bringing: { address, title }, open: '', turning: false, connecting: false, menu: false, trouble: null })
  show()
  try {
    if (!await canBeRead(file)) return void (desk.trouble = { code: 'file_not_read', facts: {}, say: say('desk.file_not_read', { file: file.name }), repairs: [] })
    const form = new FormData()
    form.append('image', file, file.name || 'drawing.png')
    form.append('subfolder', 'underlight')
    form.append('type', 'input')
    const answer = await fetch('/api/upload/image', { method: 'POST', body: form })
    const { subfolder, name } = answer.ok ? await answer.json() : {}
    const brought = await act(way(), { file: name ? `${subfolder}/${name}` : file.name, title })
    if (brought) await layDown(brought)
    if (brought) desk.workflows?.carries(file, `${subfolder}/${name}`, brought.sheet)
  } catch {
    desk.closed = true
  } finally {
    desk.bringing = null
    followTop()
    show()
    setTimeout(() => URL.revokeObjectURL(address), 2000)
  }
}

/** The picture of the desk takes the place of the file only when the browser has it. */
async function layDown({ sheet, version }) {
  const known = desk.heard[sheet], paper = await act('read_sheet', { sheet })
  if (!paper) return
  const picture = new Image()
  picture.src = pictureAt(nameOf(sheet, version), paper.versions.find(one => one.id === version).picture, widest())
  await picture.decode().catch(() => {})
  desk.unsent = false
  desk.bringing = null
  lay(paper, known)
}

function tell(key) {
  sign.hidden = !key
  sign.textContent = key ? say(key) : ''
}

/** A picture of the page itself that is dragged also calls itself a file. */
let ours = false
addEventListener('dragstart', () => { ours = true })
addEventListener('dragend', () => { ours = false })
const files = event => !ours && [...event.dataTransfer?.types ?? []].includes('Files')
addEventListener('dragenter', event => { if (files(event)) { deep++; if (!desk.bringing) tell('colours.drop') } })
addEventListener('dragleave', event => { if (files(event) && --deep <= 0) { deep = 0; tell('') } })
addEventListener('dragover', event => { if (files(event)) { event.preventDefault(); event.dataTransfer.dropEffect = 'copy'; if (!desk.bringing) tell(isWallpaper(event.target) ? 'themes.drop' : 'colours.drop') } })
addEventListener('drop', event => {
  if (!files(event)) return
  event.preventDefault()
  deep = 0
  tell('')
  isWallpaper(event.target) ? layBehind(event.dataTransfer.files[0]) : bring(event.dataTransfer.files[0])
})
addEventListener('paste', event => {
  const file = [...event.clipboardData?.files ?? []].find(one => one.type.startsWith('image/'))
  if (file) { event.preventDefault(); bring(file) }
})

/** A telephone offers its camera only for pictures of every kind. */
const byHand = matchMedia('(pointer: coarse)')
export const choosePicture = () => {
  if (!desk.opened || !way()) return
  chosen.accept = byHand.matches ? 'image/*' : TAKEN
  chosen.click()
}
