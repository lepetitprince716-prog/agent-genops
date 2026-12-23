import { h } from './dom.js'
import { ask, say } from './server.js'
import { desk, show } from './state.js'
import { fetchFirst } from './actions.js'
import { act } from './sign.js'

const told = {}
let looked = '', open = false

async function learn(model) {
  told[model] ??= { waits: true }
  const answer = await ask('what_is_missing', { model })
  told[model] = answer.ok ? answer.result : { files: [] }
  show()
  return told[model]
}

/** What this model still needs on this computer, or null when it is here or on its way. */
export function lacking(model) {
  if (!model?.lacks || !desk.offers.has('what_is_missing')) return null
  if (Object.values(desk.tasks).some(task => task.kind === 'download' && task.state === 'running')) return void delete told[model.loads]
  const known = told[model.loads] ?? void learn(model.loads)
  return known?.files?.length ? { ...known, model: model.loads } : null
}

export const lackKey = lack => lack && [lack.model, lack.bytes, lack.free, looked === lack.model, open]

/** The button says how much is missing. Where it goes is told to who asks. */
export const lackAct = () => act('file', say('desk.lack.show'), { 'aria-expanded': String(open), onclick: () => { open = !open; show() } })

/** Where it goes, and the way for somebody who has the file already. */
export function lackRow(lack, given) {
  const put = looked === lack.model
  return open && h('div', { class: 'lack' },
    h('p', { class: 'quiet', role: 'status' }, put ? say('desk.lack.put', { folder: lack.folder }) : say('desk.lack.where', { folder: lack.folder, free: lack.free })),
    act('check', say('desk.lack.have'), { onclick: async () => {
      const now = await learn(lack.model)
      if (now.files.length && now.bytes) { looked = lack.model; return show() }
      looked = ''
      fetchFirst(lack.model, given())
    } }),
    put && h('details', { class: 'files' }, h('summary', {}, say('desk.lack.which')), h('ul', {}, ...lack.files.map(file => h('li', {}, file)))))
}
