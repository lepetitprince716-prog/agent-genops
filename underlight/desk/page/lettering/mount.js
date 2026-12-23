import { $, h } from '../dom.js'
import { act, sendOrKeep } from '../actions.js'
import { say, spoken } from '../server.js'
import { desk, nameOf, pictureAt, show } from '../state.js'
import { size } from '../tasks.js'
import { lettering } from './lettering.js'

const here = (version, name) => name + version.picture

export function letterButton(version, name) {
  if (!desk.lettering) return null
  const said = version.card !== desk.lettering ? 'open' : version.settings.poster?.shown.length > 1 ? 'choose' : 'change'
  return h('button', { type: 'button', id: 'letter-it', onclick: () => put(here(version, name)) }, say(`lettering.${said}`))
}

async function put(on) {
  desk.lettersOn = on
  show()
  await null
  on ? $('table').scrollIntoView({ block: 'start' }) : $('letter-it')?.focus()
}

export function lettersOver(version, name, width) {
  let bare = version.id
  return lettering({
    language: spoken(), say, size, away: () => put(''),
    async take() {
      const taken = await act('take_letters', { sheet: desk.sheet.id, version: version.id })
      if (!taken) return null
      bare = taken.version
      return { ...taken, picture: pictureAt(nameOf(desk.sheet.id, bare), taken.file, width) }
    },
    async fetchFonts(script, told) {
      const begun = await act('get_fonts', { script })
      if (!begun) return false
      while (!begun.ready) {
        const task = desk.tasks[begun.task]
        if (task && task.state !== 'running') return task.state === 'done'
        told(task?.total ? task.done / task.total : 0)
        await new Promise(resolve => setTimeout(resolve, 200))
      }
      return true
    },
    keep: poster => sendOrKeep('draw', { idea: poster.shown[0].blocks.find(block => block.role === 'title')?.words ?? desk.sheet.title, card: desk.lettering, sheet: desk.sheet.id, settings: { picture: bare, poster } })
  })
}
