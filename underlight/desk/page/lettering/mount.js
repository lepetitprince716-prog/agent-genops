import { act, sendOrKeep } from '../actions.js'
import { ask, say, size, spoken } from '../server.js'
import { desk, nameOf, pictureAt, show } from '../state.js'
import { begun } from '../begun.js'
import { nameOfTool } from '../taking.js'
import { lettering } from './lettering.js'

function put(on) {
  desk.lettersOn = on
  show()
}

export function lettersOver(version, name, width) {
  let bare = version.id
  return lettering({
    language: spoken(), name: nameOfTool('lettersOn'), say, size, away: () => put(''), begun: begun('lettersOn', name),
    async take() {
      const sheet = desk.sheet.id, taken = await act('take_letters', { sheet, version: version.id })
      if (!taken) return null
      bare = taken.version
      return { ...taken, picture: pictureAt(nameOf(sheet, bare), taken.file, width) }
    },
    async fetchFonts(script, told) {
      const begun = await act('get_fonts', { script })
      if (!begun) return false
      let { here = [] } = begun
      for (let turn = 1; !begun.ready; turn++) {
        const task = desk.tasks[begun.task]
        if (task && task.state !== 'running') return task.state === 'done'
        if (turn % 10 === 0) here = (await ask('get_fonts', { script })).result?.here ?? here // eslint-disable-line own/heard -- asked again a moment later
        told(task?.total ? task.done / task.total : 0, here)
        await new Promise(resolve => setTimeout(resolve, 200))
      }
      return true
    },
    keep: poster => sendOrKeep('draw', { idea: poster.shown[0].blocks.find(block => block.role === 'title')?.words ?? desk.sheet.title, card: desk.lettering, sheet: desk.sheet.id, settings: { picture: bare, poster } })
  })
}
