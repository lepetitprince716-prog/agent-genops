import { app } from '/scripts/app.js'
import { ask, hear, say } from './hub.js'
import { h } from './pencil.js'
import { heed, look, said } from './said.js'
import { current, facts, open } from './sheet.js'
import { standing } from './table.js'

const SOON = 900

/** What is wrong, in one line above the button, and a quiet second one. */
export const line = h('div', { className: 'ul-short', role: 'status', hidden: true })

let model = '', missing = null, task = null, failed = ''

const store = name => document.querySelector('#vue-app')?.__vue_app__?.config.globalProperties.$pinia?._s.get(name)

/** What the sheet needs and this computer does not have, or null. */
export function lack() {
  if (!missing?.files.length) return null
  const busy = task?.state === 'running'
  return { busy, size: missing.size, share: busy && task.total ? Math.floor(100 * task.done / task.total) : 0, get, stop: () => ask('stop', { id: task.id }) }
}

async function find() {
  const kind = facts()?.kinds.find(({ id }) => id === current()?.choice)
  model = kind?.model ?? ''
  const wanted = model
  const found = model ? await ask('what_is_missing', { model }).catch(() => null) : null
  if (wanted !== model) return
  missing = found
  if (found?.task && task?.id !== found.task) task = { id: found.task, state: 'running', done: 0, total: 0 }
  show()
}

async function get() {
  failed = ''
  try {
    const begun = await ask('get_ready', { model })
    if (begun.task) task ??= { id: begun.task, state: 'running', done: 0, total: 0 }
    else await arrived()
  } catch (error) {
    failed = error.message
  }
  show()
}

/** ComfyUI reads its folders again, and the sheet is laid anew so that it names the files as they are called here. */
async function arrived() {
  const mark = current()
  task = null
  await app.refreshComboInNodes?.()
  await find()
  if (mark && mark === current() && !missing?.files.length) look(true)
}

hear(told => {
  if (told.kind !== 'task' || !missing || !(told.task.id === task?.id || told.task.facts?.models?.includes(model))) return
  task = told.task
  if (task.state === 'done') return arrived()
  if (task.state === 'failed') failed = task.trouble?.say ?? ''
  if (task.state !== 'running') task = null
  show()
})

const quiet = document.head.appendChild(document.createElement('style'))

/** ComfyUI's red goes only where our line tells the same, and comes back with everything our line does not know of. */
function hush() {
  const now = said()
  quiet.textContent = ''
  const candidates = store('missingModel')?.missingModelCandidates?.filter(({ isMissing }) => isMissing !== false)
  if (!now || !missing?.files.length || !candidates || !foot()) return
  const told = ({ name }) => missing.files.includes(String(name).split(/[\\/]/).pop())
  const mine = candidates.filter(({ nodeId, sourceExecutionId }) => String(sourceExecutionId ?? nodeId).split(':')[0] === String(now.node.id))
  const node = `:root[data-underlight-sheet] .lg-node[data-node-id="${now.node.id}"][data-error=missing]`
  if (mine.every(told)) quiet.textContent += `${node} [data-part=node-frame] { --tw-ring-shadow: 0 0 #0000 !important; box-shadow: none !important; outline: 0 !important; } ${node} [data-part=node-footer] button:not([data-testid=subgraph-enter-button]) { display: none; }`
  const others = ['missingMedia', 'missingNodesError', 'executionError'].some(name => hasMore(store(name)))
  if (candidates.every(told) && !others) quiet.textContent += ' :root[data-underlight-sheet] [data-testid=error-overlay] { display: none; }'
}

const foot = () => line.isConnected

function hasMore(its) {
  if (!its) return true
  const all = [its.missingMediaCandidates, its.missingNodesError?.nodeTypes, its.lastNodeErrors && Object.keys(its.lastNodeErrors), its.lastExecutionError && [1], its.lastPromptError && [1]]
  return all.some(list => list?.length > 0)
}

function show() {
  const now = said()
  if (!now) return
  const lacks = lack(), broken = now.mark.trouble ?? ''
  const text = failed || (lacks ? say(lacks.busy ? 'editor.getting' : 'editor.lacks', { ...lacks, count: missing.files.length }) : broken)
  const more = lacks && !lacks.busy && !failed ? say('editor.lacks.where', { folder: missing.folder, free: missing.free }) : ''
  line.hidden = !text
  if (line.textContent !== text + more) line.replaceChildren(h('span', {}, text), ...(more ? [h('small', {}, more)] : []))
  hush()
}

let left = () => {}
standing(async (sheets, why) => {
  if (why === 'left') return left(), quiet.textContent = ''
  if (why === 'open' || why === 'tab') {
    missing = task = null
    failed = ''
    await Promise.race([find(), new Promise(done => setTimeout(done, SOON))])
    left()
    left = store('missingModel')?.$subscribe(() => setTimeout(hush)) ?? (() => {})
  }
  show()
})
heed(show)
