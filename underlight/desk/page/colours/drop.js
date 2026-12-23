import { $, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, show, view } from '../state.js'
import { act, lift } from '../actions.js'

/** A file from outside becomes a sheet: dropped anywhere, pasted, or chosen with the button. A drawing on paper is taken off its paper. */
const TAKEN = '.png,.jpg,.jpeg,.webp,.tif,.tiff,.psd,.bmp'
const chosen = h('input', { type: 'file', accept: TAKEN, hidden: true, onchange: () => { bring(chosen.files[0]); chosen.value = '' } })
const sign = h('p', { class: 'dropping', role: 'status', hidden: true })
document.body.append(chosen, sign)

let bringing = false, deep = 0

async function bring(file) {
  if (!file || bringing || desk.closed) return
  bringing = true
  tell('colours.bringing')
  try {
    const form = new FormData()
    form.append('image', file, file.name || 'drawing.png')
    form.append('subfolder', 'underlight')
    form.append('type', 'input')
    const answer = await fetch('/upload/image', { method: 'POST', body: form })
    const { subfolder, name } = answer.ok ? await answer.json() : {}
    const brought = await act('bring_drawing', { file: name ? `${subfolder}/${name}` : file.name, title: file.name.replace(/\.\w+$/, '') })
    if (brought) await lift(brought.sheet)
  } catch {
    desk.closed = true
    show()
  } finally {
    bringing = false
    tell('')
  }
}

function tell(key) {
  sign.hidden = !key
  sign.textContent = key ? say(key) : ''
}

const files = event => [...event.dataTransfer?.types ?? []].includes('Files')
addEventListener('dragenter', event => { if (files(event)) { deep++; if (!bringing) tell('colours.drop') } })
addEventListener('dragleave', event => { if (files(event) && --deep <= 0) { deep = 0; if (!bringing) tell('') } })
addEventListener('dragover', event => { if (files(event)) { event.preventDefault(); event.dataTransfer.dropEffect = 'copy' } })
addEventListener('drop', event => {
  if (!files(event)) return
  event.preventDefault()
  deep = 0
  tell('')
  bring(event.dataTransfer.files[0])
})
addEventListener('paste', event => {
  const file = [...event.clipboardData?.files ?? []].find(one => one.type.startsWith('image/'))
  if (file) { event.preventDefault(); bring(file) }
})

const button = h('button', { type: 'button', class: 'bring', onclick: () => chosen.click() })
view(() => {
  const ready = desk.opened && !desk.firstStart && desk.offers.has('bring_drawing')
  button.hidden = !ready
  if (!ready) return
  button.textContent = say('colours.bring')
  if (!button.isConnected) $('side').append(button)
})
