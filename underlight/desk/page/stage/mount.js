import { $, h } from '../dom.js'
import { act, lift, sendOrKeep } from '../actions.js'
import { ask, say } from '../server.js'
import { desk, show, top, view } from '../state.js'
import { stage } from './stage.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('page.css', import.meta.url).href }))

let element = null, sheet = '', written = ''

/** The table shows the stage while it is up, whatever happens to the sheet under it. */
export const staged = () => element

export const stageButton = version => desk.offers.has('open_stage') && version.settings.stage ? h('button', { type: 'button', id: 'set-the-stage', onclick: () => setUp(desk.sheet.id, version.id) }, say('stage.open')) : null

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
    given, words: given.idea, say, keep, away: put_away,
    strength: { ...given.strength }, models: given.models.length > 1 && { all: given.models, now: given.model, held: given.model_held },
    async draw({ stage: made, words, strength, model }) {
      await keep(made)
      await sendOrKeep('draw', { idea: words, card: given.card, sheet, model, settings: strength === null ? {} : { strength } })
      if (!desk.trouble) put_away()
    }
  })
  document.body.classList.add('staging')
  show()
}

function put_away() {
  element = null
  document.body.classList.remove('staging')
  show()
}

/** What the person's AI set meanwhile comes onto the stage at once. */
let asked = ''
view(async () => {
  if (!element || desk.sheet?.id !== sheet) return
  const newest = desk.sheet.versions.findLast(version => version.settings.stage), now = newest && JSON.stringify(newest.settings.stage)
  if (!now || now === written || now === asked || newest.touched.includes('stage')) return
  asked = now
  const { ok, result } = await ask('open_stage', { sheet, version: newest.id })
  if (ok && element) { written = JSON.stringify(result.stage); element.take(result) }
})

const begin = h('button', { type: 'button', class: 'bring', id: 'new-stage', onclick: () => setUp() })
view(() => {
  begin.hidden = !desk.opened || desk.firstStart || !desk.offers.has('open_stage')
  if (begin.hidden) return
  begin.textContent = say('stage.begin')
  if (!begin.isConnected) $('side').append(begin)
})

export { top }
