import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { hear } from './hub.js'
import { front, markOf, standing } from './table.js'

const runs = new Map(), jobs = new Map(), onTheWay = [], acts = new Set()
const page = document.documentElement
export const MOVES = /\.(mp4|webm|mkv|mov)$/i
const keyOf = (mark, id) => mark?.sheet || id
const here = () => markOf(front()) && keyOf(markOf(front()), front().id)

/** What happens on the sheet in front. `at` is the path of the node at work, `share` goes from 0 to 1, `left` is in seconds and null when nobody
 *  knows it, `preview` is an address for an image or empty. */
export function moment() {
  const run = runs.get(here())
  if (!run?.phase) return { phase: markOf(front())?.shown ? 'done' : 'rest', at: '', share: 0, left: null, preview: '' }
  const left = run.phase === 'drawing' && run.expected && run.since ? Math.ceil(run.expected - (Date.now() - run.since) / 1000) : 0
  return { phase: run.phase, at: run.at, share: run.share, left: left > 0 ? left : null, preview: run.preview }
}

/** `act(moment)` is called now and at every change. Returns a function that ends it. */
export function follow(act) {
  acts.add(act)
  act(moment())
  return () => acts.delete(act)
}

let clock = 0
function tell(key = here()) {
  if (key !== here()) return
  const now = moment()
  if (here()) page.dataset.ulPhase = now.phase
  else delete page.dataset.ulPhase
  clearTimeout(clock)
  if (now.left !== null) clock = setTimeout(tell, 1000)
  for (const act of acts) {
    try {
      act(now)
    } catch (error) {
      console.error('Underlight', error)
    }
  }
}

/** A small picture is given back once every place that shows it has had time for the next one. */
const giveBack = (address, after) => address?.startsWith('blob:') && setTimeout(URL.revokeObjectURL, after, address)

function begin(key) {
  const before = runs.get(key)
  giveBack(before?.preview, 2000)
  const run = { phase: 'drawing', at: '', share: 0, preview: '', steps: {}, over: before?.over ?? new Set(), owed: before?.owed ?? 0 }
  runs.set(key, run)
  return run
}

function end(key, phase) {
  const run = runs.get(key)
  if (run?.phase !== 'drawing') return
  if (run.version) run.over.add(run.version)
  else run.owed++
  giveBack(run.preview, 10000)
  Object.assign(run, { phase, at: '', preview: '', share: phase === 'done' ? 1 : 0 })
  tell(key)
}

const before = key => key === here() && !markOf(front())?.shown ? 'rest' : 'done'

/** A run of ours is known before its first message: ComfyUI may be done before its own answer arrives. */
let stock, itsOwn
async function queue(number, data, options, ...rest) {
  const mark = data?.workflow?.extra?.underlight
  if (!mark) return stock.call(this, number, data, options, ...rest)
  const key = keyOf(mark, data.workflow.id)
  onTheWay.push(key)
  begin(key)
  tell(key)
  try {
    const wanted = options?.previewMethod && options.previewMethod !== 'default' ? options : { ...options, previewMethod: 'auto' }
    const answer = await stock.call(this, number, data, wanted, ...rest)
    if (answer?.prompt_id) jobs.set(answer.prompt_id, key)
    return answer
  } catch (error) {
    end(key, 'broken')
    throw error
  } finally {
    onTheWay.splice(onTheWay.indexOf(key), 1)
  }
}

function hearRuns(on) {
  if (on && !stock) {
    itsOwn = Object.hasOwn(api, 'queuePrompt')
    stock = api.queuePrompt
    api.queuePrompt = queue
  } else if (!on && stock && api.queuePrompt === queue) {
    if (itsOwn) api.queuePrompt = stock
    else delete api.queuePrompt
    stock = null
  }
}

function listen(event, act) {
  api.addEventListener(event, ({ detail }) => {
    const id = detail?.prompt_id ?? detail?.jobId
    if (!jobs.has(id) && onTheWay.length) jobs.set(id, onTheWay[0])
    const key = jobs.get(id)
    if (key) act(runs.get(key), detail, key)
  })
}

listen('execution_start', (run, told, key) => {
  if (run.phase !== 'drawing') run = begin(key)
  run.since = Date.now()
  tell(key)
})
listen('progress_state', (run, { nodes }, key) => {
  if (run.phase !== 'drawing') return
  for (const [id, { value, max }] of Object.entries(nodes)) if (max > 1) run.steps[id] = [value, max]
  const all = Object.values(run.steps), sum = side => all.reduce((sum, step) => sum + step[side], 0)
  run.share = Math.max(run.share, all.length ? sum(0) / sum(1) : 0)
  run.at = Object.keys(nodes).find(id => nodes[id].state === 'running') ?? run.at
  tell(key)
})
listen('b_preview_with_metadata', (run, { blob }, key) => {
  if (run.phase !== 'drawing') return
  giveBack(run.preview, 2000)
  run.preview = URL.createObjectURL(blob)
  tell(key)
})
listen('execution_success', (run, told, key) => end(key, 'done'))
listen('execution_error', (run, told, key) => end(key, 'broken'))
listen('execution_interrupted', (run, told, key) => end(key, before(key)))

/** The run that makes this version, also when the page or a chat began it. None when it is over, however late its messages come. */
function runOf(sheet, version) {
  let run = runs.get(sheet)
  if (run?.over.has(version)) return
  if (run && run.phase !== 'drawing' && run.owed) {
    run.owed--
    run.over.add(version)
    return
  }
  if (run?.phase !== 'drawing') run = begin(sheet)
  run.version = version
  return run
}

const ENDS = { done: 'done', failed: 'broken', stopped: '' }

hear(told => {
  if (told.kind === 'progress') {
    const run = runOf(told.sheet, told.version)
    if (!run) return
    run.expected = told.expected
    run.share = Math.max(run.share, told.share)
    run.at = told.at ?? run.at
    run.since ??= Date.now() - told.passed * 1000
    tell(told.sheet)
  } else if (told.kind === 'preview') {
    const run = runOf(told.sheet, told.version)
    if (!run || run.preview.startsWith('blob:')) return
    run.preview = api.apiURL(`/underlight/preview/${told.sheet}?number=${told.number}`)
    tell(told.sheet)
  } else if (told.kind === 'sheet') {
    const { id, now, versions } = told.sheet, top = versions.find(each => each.id === now)
    for (const each of versions) {
      if (!(each.state in ENDS)) continue
      const run = runs.get(id)
      if (run?.phase === 'drawing' && run.version === each.id) end(id, ENDS[each.state] || before(id))
      else if (run) run.over.add(each.id)
    }
    if (top?.state === 'waiting' || top?.state === 'drawing') runOf(id, top.id) && tell(id)
    // The picture is put on the sheet by whoever hears this after us.
    else if (top?.state === 'done') setTimeout(tell)
  }
})

/** The finished picture on the sheet that gives it. ComfyUI takes everything for a still that is not said to move. */
export function showPicture(shown) {
  const id = Object.entries(markOf(front())?.parts ?? {}).find(([, name]) => name === 'save')?.[0]
  if (shown && id) app.nodeOutputs[id] = { images: [shown], ...MOVES.test(shown.filename) && { animated: [true] } }
}

standing((sheets, why) => {
  hearRuns(why !== 'left')
  const run = runs.get(here())
  if (why === 'open' && run && run.phase !== 'drawing' && (!run.version || run.version !== markOf(front()).version)) run.phase = ''
  tell()
})
