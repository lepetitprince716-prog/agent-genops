import { h } from './dom.js'
import { ask, say } from './server.js'
import { desk, show } from './state.js'
import { fetchFirst } from './actions.js'
import { act } from './sign.js'

const told = {}
let looked = ''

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

export const lackKey = lack => lack && [lack.model, lack.bytes, lack.free, looked === lack.model]

/** What is missing, where it goes, and the way for somebody who has the file already. */
export function lackRow(lack, given) {
  return h('div', { class: 'top lack' },
    h('p', { class: 'short' }, say(lack.files.length > 1 ? 'desk.lack.files' : 'desk.lack.file', { count: lack.files.length }), h('span', {}, looked === lack.model ? say('desk.lack.put', { files: lack.files.join(', '), folder: lack.folder }) : say('desk.lack.where', { folder: lack.folder, free: lack.free }))),
    h('div', { class: 'acts' }, act('file', say('desk.lack.have'), { onclick: async () => {
      const now = await learn(lack.model)
      if (now.files.length && now.bytes) { looked = lack.model; return show() }
      looked = ''
      fetchFirst(lack.model, given())
    } })))
}
