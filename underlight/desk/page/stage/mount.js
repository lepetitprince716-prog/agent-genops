import { h } from '../dom.js'
import { act, lift, sendOrKeep } from '../actions.js'
import { ask, say } from '../server.js'
import { desk, show, top, view } from '../state.js'
import { stage } from './stage.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('page.css', import.meta.url).href }))

let element = null, sheet = '', written = ''

/** The table shows the stage while it is up, whatever happens to the sheet under it. */
export const staged = () => element

export async function setUp(from = '', version = '') {
  const given = await act('open_stage', { sheet: from, version })
  if (!given) return
  sheet = from
  written = JSON.stringify(given.stage)
  let saving = Promise.resolve()
  const keep = made => saving = saving.then(async () => {
    const kept = await act('keep_stage', { stage: made, sheet })
    if (!kept) return
    written = JSON.stringify(made)
    if (sheet !== kept.sheet) { sheet = kept.sheet; await lift(sheet) }
  })
  element = stage({
    given, words: given.idea, say, keep, away: putAway,
    strength: { ...given.strength }, models: given.models.length > 1 && { all: given.models, now: given.model, held: given.model_held },
    more: desk.offers.has('open_in_blender') && given.blender ? [{ say: say('stage.blender'), told: say('stage.in_blender'), act: () => act('open_in_blender', { sheet }) }] : [],
    async takePose(file) {
      const form = new FormData()
      form.append('image', file, file.name)
      form.append('subfolder', 'underlight')
      form.append('type', 'input')
      const answer = await fetch('/upload/image', { method: 'POST', body: form })
      if (!answer.ok) return null
      const { subfolder, name } = await answer.json()
      let found
      do found = await act('take_pose', { picture: `${subfolder}/${name}` })
      while (found && !found.ready && element)
      return found
    },
    async draw({ stage: made, words, strength, model }) {
      await keep(made)
      await sendOrKeep('draw', { idea: words, card: given.card, sheet, model, settings: strength === null ? {} : { strength } })
      if (!desk.trouble) putAway()
    }
  })
  document.body.classList.add('staging')
  show()
}

function putAway() {
  element = null
  document.body.classList.remove('staging')
  show()
}

/** What the person's AI set meanwhile comes onto the stage at once, and a picture that begins takes its place. */
let asked = ''
view(async () => {
  if (!element || desk.sheet?.id !== sheet) return
  if (['waiting', 'drawing'].includes(top()?.state)) return putAway()
  const newest = desk.sheet.versions.findLast(version => version.settings.stage), now = newest && JSON.stringify(newest.settings.stage)
  if (!now || now === written || now === asked || newest.touched.includes('stage') && !newest.touched.includes('blender')) return
  asked = now
  const { ok, result } = await ask('open_stage', { sheet, version: newest.id })
  if (ok && element) { written = JSON.stringify(result.stage); element.take(result) }
})
