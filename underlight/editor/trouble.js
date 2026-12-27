import { app } from '/scripts/app.js'
import { answer, ask, hear, say } from './hub.js'
import { follow, moment } from './moment.js'
import { layAgain } from './place.js'
import { h } from './signs.js'
import { heed, look, said, wordless } from './said.js'
import { askAi, broughtHere, byHand, current, facts, lay, open, values } from './sheet.js'
import { standing } from './table.js'

const SOON = 900, TOLD_BY_THEN = 1500, PAGE = '/underlight/', SEE = 'see'

/** What is wrong, in one line above the button, with a quiet second one and what can be done about it. */
export const line = h('div', { className: 'ul-short', role: 'status', hidden: true })

/** `missing`: what `what_is_missing` said of this model. `task`: the download. `refused`: why it did not begin or broke off.
 *  `broken`: why the last picture did not come. `said_back`: what a repair answered. A trouble is `{ say, repairs, facts }`, as the desk tells it. */
let model = '', missing = null, task = null, refused = null, broken = null, answered = '', busy = false
/** The model that is fetched to stand in for the one that cannot be. */
let instead = ''

const store = name => document.querySelector('#vue-app')?.__vue_app__?.config.globalProperties.$pinia?._s.get(name)
const worded = given => given?.text ? say(given.text, Object.fromEntries(Object.entries(given).map(([name, value]) => [name, worded(value)]))) : given

/** What the sheet needs and this computer does not have where ComfyUI looks, or null. */
export function lack() {
  if (!missing?.files.length || stranger()) return null
  if (task) return { going: true, share: task.total ? Math.floor(100 * task.done / task.total) : 0, stop: () => ask('stop', { id: task.id }) }
  const again = refused?.repairs?.find(repair => repair.do === 'get_ready')?.say
  return { word: again ?? (missing.bytes ? say('desk.first.fetch', { size: missing.size }) : say('editor.lacks.take')), get: () => get() }
}

/** A file from elsewhere names its models itself, and nobody here knows where to fetch them. ComfyUI's list of what is wrong knows, so our line leads there. */
const toTheList = () => document.querySelector('[data-testid=error-overlay-see-errors]')
const named = () => [...new Set((store('missingModel')?.missingModelCandidates ?? []).filter(({ isMissing }) => isMissing !== false).map(({ name }) => String(name).split(/[\\/]/).pop()))]
const stranger = () => Boolean(current() && !current().card)

/** A style on this sheet that is not on this computer. What came of the last try goes before it. */
const gone = () => broken ? null : facts()?.gone
const needs = () => facts()?.kinds.find(({ id }) => id === current()?.choice)?.model ?? ''

async function find() {
  if (stranger()) {
    const files = named()
    if (files.join() === missing?.files.join()) return
    missing = { files }
    return changed()
  }
  const wanted = model = needs()
  const found = wanted ? await ask('what_is_missing', { model: wanted }).catch(() => null) : null
  if (wanted !== model) return
  missing = found
  if (found?.task && task?.id !== found.task) task = { id: found.task, done: 0, total: 0, facts: {} }
  changed()
}

/** The button stands in `go.js` and hears of this through `look`. */
function changed() {
  show()
  look(true)
}

async function get(name = 'get_ready', wanted = instead || model) {
  refused = null
  try {
    const begun = await ask(name, { model: wanted })
    if (name === 'get_instead') instead = begun.model
    if (begun.ready) return arrived()
    if (begun.asked) {
      refused = { say: begun.question, repairs: [{ do: 'answer_request', with: { id: begun.asked, yes: true }, say: say('desk.yes') }] }
      return changed()
    }
    task ??= { id: begun.task, done: 0, total: 0, facts: {} }
  } catch (error) {
    refused = error.trouble ?? { say: error.message }
  }
  changed()
}

/** ComfyUI reads its folders again and takes its own red away. A sheet whose model has another one standing in for it is laid for that one. */
async function arrived() {
  const other = facts()?.kinds.find(kind => instead && kind.model === instead)
  task = refused = null
  instead = ''
  await app.refreshComboInNodes?.()
  await store('missingModel')?.refreshMissingModels?.()
  if (other) await lay({ model: other.id })
  await find()
}

hear(told => {
  if (told.kind === 'task' && (told.task.id === task?.id || (told.task.kind === 'download' && told.task.facts.models?.includes(model)))) {
    const { state, trouble } = told.task
    if (state === 'running') task = told.task
    else if (state === 'done') return arrived()
    else {
      task = null
      refused = state === 'failed' ? trouble : null
      return find()
    }
    changed()
  }
  if (told.kind === 'sheet' && told.sheet.id === current()?.sheet && told.sheet.versions.at(-1)?.state === 'failed') whyBroken()
})

/** Asked for instead of taken from the message, because the message speaks the language of whoever drew. */
async function whyBroken() {
  const sheet = current()?.sheet
  const paper = await ask('read_sheet', { sheet }).catch(() => null)
  if (!paper || current()?.sheet !== sheet || moment().phase === 'drawing') return
  const top = paper.versions.find(({ id }) => id === paper.now)
  if (top?.state !== 'failed' || !top.trouble) return
  broken = top.trouble
  show()
}

/** ComfyUI did not take the job at all, so the desk has never heard of it. */
function whyRefused() {
  if (broken || gone() || missing?.files.length || moment().phase !== 'broken') return
  const refused = Object.values(app.lastNodeErrors ?? {}).flatMap(({ errors }) => errors.map(({ details }) => details ?? '')), lacks = ['cards.choose.image', 'cards.choose.file', 'cards.nothing_written'].map(key => say(key)).find(said => refused.some(details => details.includes(said)))
  if (lacks) {
    broken = { say: lacks, repairs: [] }
    return show()
  }
  const wrong = Object.values(app.lastNodeErrors ?? {}).flatMap(({ class_type: node, errors }) => errors.map(({ message, details }) => `${node}: ${message} ${details ?? ''}`.trim()))
  const detail = wrong.join('; ') || store('executionError')?.lastPromptError?.message
  if (!detail) return
  broken = { say: say('trouble.graph_refused', { detail }), repairs: [{ do: 'check_computer', with: {}, say: say('trouble.graph_refused.check_computer') }] }
  show()
}

/** Do what a trouble offers, here where it can be done here, else on the page. */
async function repair({ do: name, with: given }) {
  if (name === SEE) return toTheList()?.click()
  if (busy) return
  busy = true
  show()
  try {
    if (name === 'check_computer') {
      const { wrong, fine } = await ask(name, {})
      answered = wrong[0]?.say ?? fine
      if (wrong.length) broken = { ...broken, repairs: wrong[0].repairs }
    } else if (['repair', 'restart_comfyui'].includes(name)) {
      const { result, next } = await answer(name, given)
      answered = result.did ?? ''
      if (broken) broken = { ...broken, repairs: next?.do === 'restart_comfyui' ? [next] : [] }
    } else if (name === 'make') await drawAgain(given)
    else if (name === 'draw_again') await ask(name, given)
    else if (name === 'get_ready') {
      model = given.model
      await get()
    } else if (name === 'answer_request') {
      const { answer: came } = (await ask(name, given)).request
      refused = came.ok ? null : came.trouble
      if (came.ok) task ??= { id: came.result.task, done: 0, total: 0, facts: {} }
      changed()
    } else if (name === 'get_instead') await get(name, given.model)
    else if (name === 'write_letter') await askAi()
    else window.open(`${PAGE}#${current().sheet}`, 'underlight')
  } catch (error) {
    broken = error.trouble ?? { say: error.message }
  } finally {
    busy = false
    show()
  }
}

/** What the person holds stays theirs. A file from elsewhere has no sheet on this desk, so its picture comes on a new one. */
async function drawAgain(given) {
  const { choice } = current(), known = Boolean(given.sheet), holdsModel = known && facts().touched?.includes('model')
  const { sheet, version } = await ask('draw', {
    ...given, ...!known && { idea: values().words },
    model: holdsModel ? given.model ?? choice : known && given.model === choice ? '' : given.model ?? '',
    settings: known ? { ...byHand(), ...given.settings } : { ...given.settings, ...byHand() },
  })
  if (sheet !== current()?.sheet) await open(sheet, version)
}

const quiet = document.head.appendChild(document.createElement('style'))
const ROOT = ':root[data-underlight-sheet]:not([data-ul-inside])', INSIDE = ':root[data-underlight-sheet][data-ul-inside]'

/** ComfyUI's red goes only where our line tells the same, and comes back with everything our line does not know of. */
function hush() {
  const now = said() ?? wordless(), candidates = store('missingModel')?.missingModelCandidates?.filter(({ isMissing }) => isMissing !== false) ?? []
  const calm = where => `${ROOT} .lg-node${where} [data-testid=node-state-outline-overlay] { display: none !important; } ${ROOT} .lg-node${where} [data-part=node-frame] { --tw-ring-shadow: 0 0 #0000 !important; box-shadow: none !important; outline: 0 !important; } ${ROOT} .lg-node${where} :is(button[data-part=node-footer], [data-part=node-footer] button):not([data-testid=subgraph-enter-button]), ${ROOT} .lg-node${where}:has(.ul-head [data-ul-name=enter]) div[data-part=node-footer] { display: none !important; } `
  let rules = ''
  if (now && line.isConnected && store('missingModel')) {
    const plain = name => String(name).split(/[\\/]/).pop(), known = [...missing?.files ?? [], ...Object.values(gone()?.facts ?? {}).map(plain)], told = ({ name }) => known.includes(plain(name))
    const hosts = new Set(candidates.map(({ nodeId, sourceExecutionId }) => String(sourceExecutionId ?? nodeId).split(':')[0]))
    for (const host of hosts) if (candidates.filter(({ nodeId, sourceExecutionId }) => String(sourceExecutionId ?? nodeId).split(':')[0] === host).every(told)) rules += calm(`[data-node-id="${CSS.escape(host)}"][data-error=missing]`)
    if (broken) rules += calm('[data-error=error]')
    const others = ['missingMedia', 'missingNodesError'].some(name => hasMore(store(name))) || (!broken && hasMore(store('executionError')))
    if ((candidates.length || broken) && candidates.every(told) && !others && (!stranger() || line.querySelector('.ul-ways'))) rules += `${ROOT} [data-testid=error-overlay] { display: none; }`
  }
  // Inside, the part that lacks something says so at its foot and opens the same list. ComfyUI's note would lie on the picture.
  if (document.querySelector(`${INSIDE} .lg-node[data-error] [data-part=node-footer]`)) rules += `${INSIDE} [data-testid=error-overlay] { display: none; }`
  if (quiet.textContent !== rules) quiet.textContent = rules
}

function hasMore(its) {
  if (!its) return true
  const all = [its.missingMediaCandidates, its.missingNodesError?.nodeTypes, its.lastNodeErrors && Object.keys(its.lastNodeErrors), its.lastExecutionError && [1], its.lastPromptError && [1]]
  return all.some(list => list?.length > 0)
}

const act = offered => h('button', { type: 'button', className: 'ul-act', disabled: busy, onclick: () => repair(offered) }, offered.say)
const linked = text => text.split(/(https?:\/\/[^\s，。、）)]+)/).map((part, i) => i % 2 ? h('a', { href: part, target: '_blank', rel: 'noopener' }, part) : part)

/** A long path breaks in the middle of its words and shows whose computer this is. The drive and the end of it say where to look; the whole one comes with the pointer. */
const short = (path = '') => path.replace(/^([A-Za-z]:\\)?.*?([^\\/]+[\\/][^\\/]+)$/, (_, drive, end) => drive ? `${drive}…\\${end}` : end)

function words() {
  if (task) {
    const { said: doing, seconds_left: left } = task.facts, minutes = left >= 90
    return { quiet: true, first: worded(doing) ?? say('models.doing.download', { name: '' }), then: left ? say(minutes ? 'desk.left.minutes' : 'desk.left.seconds', { count: minutes ? Math.round(left / 60) : left }) : '' }
  }
  if (missing?.files.length) {
    if (refused) return { first: refused.say, repairs: refused.repairs?.filter(repair => repair.do !== 'get_ready') }
    const count = missing.files.length, { folder, free } = missing
    if (stranger()) return { first: say('editor.lacks', { count }), then: missing.files.join(', '), repairs: toTheList() ? [{ do: SEE, say: toTheList().textContent.trim() }] : [] }
    return missing.bytes ? { first: say('editor.lacks', { count }), then: say('editor.lacks.where', { folder: short(folder), free }), whole: folder } : { quiet: true, first: say('editor.lacks.here', { count }), then: say('editor.lacks.put', { folder: short(folder) }), whole: folder }
  }
  if (refused) return { first: refused.say, repairs: refused.repairs }
  if (broken) return { first: broken.say, then: answered, repairs: broken.repairs }
  if (gone()) return { first: gone().say, repairs: gone().repairs }
  return answered ? { quiet: true, first: answered } : null
}

let shown = '', besides = new Map()
/** What stands at its ruler already is not said here once more. */
export function leaveToRulers(ruled = atRulers()) {
  for (const [row, its] of besides) row.hidden = ruled.includes(its)
  const nothing = !words() && [...besides.keys()].every(row => row.hidden)
  if (besides.size && line.hidden !== nothing) line.hidden = nothing, layAgain()
}
const atRulers = () => 'ulKnobs' in document.documentElement.dataset ? [...document.querySelectorAll('.ul-foot .knob-brought')].map(({ textContent }) => textContent) : []

function show() {
  hush()
  if (!said() && !wordless()) return
  const more = broughtHere(), its = words(), key = JSON.stringify([its, more, busy])
  if (key === shown) return
  shown = key
  line.classList.toggle('ul-calm', its ? Boolean(its.quiet) : true)
  line.ariaBusy = busy
  besides = new Map(more.map(({ say: said, line }) => [h(its ? 'small' : 'span', {}, said), line]))
  line.replaceChildren(...its ? [h('span', {}, ...linked(its.first)), ...(its.then ? [h('small', { title: its.whole ?? '' }, its.then)] : []), ...(its.repairs?.length ? [h('div', { className: 'ul-ways' }, ...its.repairs.map(act))] : [])] : [], ...besides.keys())
  line.hidden = !its && !besides.size
  leaveToRulers()
  layAgain()
  hush()
}

let left = () => {}, waiting = 0
follow(({ phase }) => {
  clearTimeout(waiting)
  if (phase === 'drawing' && (broken || answered)) {
    broken = null
    answered = ''
    show()
  }
  if (phase === 'broken') waiting = setTimeout(whyRefused, TOLD_BY_THEN)
})

standing(async (sheets, why) => {
  if (why === 'left') return left(), quiet.textContent = shown = ''
  if (why === 'open' || why === 'tab') {
    missing = task = refused = broken = null
    answered = instead = ''
    await Promise.race([Promise.all([find(), current()?.version && whyBroken()]), new Promise(done => setTimeout(done, SOON))])
    left()
    const ends = ['missingModel', 'executionError', 'missingMedia', 'missingNodesError'].map(name => store(name)?.$subscribe(() => setTimeout(() => stranger() ? (find(), show()) : hush(), stranger() ? 200 : 0)))
    left = () => ends.forEach(end => end?.())
  }
  show()
})
/** What a sheet needs may be known only after it stands, when its file came from another desk. */
heed(now => now && !task && needs() !== model ? find() : show())
