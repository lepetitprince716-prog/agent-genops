import { ask } from '../server.js'

export const STEPS = ['choose', 'look', 'words', 'train', 'compare', 'keep']
const STAGES = { check: 'look', describe: 'words', train: 'train', compare: 'compare', keep: 'keep', kept: 'keep' }
export const stepOf = stage => STAGES[stage] ?? 'choose'

/** `data` is what the server last said. `here` is the lit sheet, everything else what the person has not sent yet. */
const UNSENT = { away: '', dropped: null, name: '', aim: 'style', row: null, cover: '', open: '', recipe: null, recipeOf: '', came: null, table: false, added: [], ways: null, own: false, folder: '', looking: false, found: null, unable: false, wrote: false, writer: '', asking: false, writing: 0, copied: undefined, version: undefined, keepName: undefined, changing: false, strengths: false, lookingAgain: false }
export const school = { data: { others: [], pictures: [] }, here: 'choose', trouble: null, questions: [], closed: false, busy: '', ...UNSENT }

const views = []
let due = false

export const view = draw => views.push(draw)

/** Another sheet or another row begins at its top. */
export const upwards = () => queueMicrotask(() => { document.querySelector('.lit .body')?.scrollTo(0, 0); scrollTo(0, 0) })

export function show() {
  if (due) return
  due = true
  queueMicrotask(() => { due = false; views.forEach(draw => draw()) })
}

/** Lay another training on the table, or a blank one. */
export async function start(training = '', blank = false) {
  const answer = await ask('open_training', { training, blank })
  if (!answer.ok) {
    school.closed = Boolean(answer.closed)
    school.trouble = answer.closed ? null : answer.trouble
    if (!answer.closed && training) return start('', true)
    return show()
  }
  const data = { pictures: [], ...answer.result }
  Object.assign(school, { data, here: data.stage === 'keep' && data.comparison?.verdict?.outcome === 'not_learnt' ? 'compare' : stepOf(data.stage), closed: false, ...UNSENT })
  history.replaceState(null, '', data.id ? `#${data.id}` : location.pathname + location.search)
  show()
}

export const reload = () => start(school.data.id ?? '', !school.data.id)

let asking = null

/** What has changed since. The lamp stays where the person left it. */
export async function refresh() {
  if (!school.data.id || asking) return asking
  const { id, mark } = school.data
  asking = ask('open_training', { training: id, known: mark })
  const answer = await asking
  asking = null
  if (school.data.id !== id) return
  if (answer.closed) school.closed = true
  else if (answer.ok && school.closed) return reload()
  if (answer.ok && !answer.result.same) school.data = { pictures: [], ...answer.result }
  if (!answer.ok || !answer.result.same) show()
}

/** One operation. The page shows what came of it before the next click. @type {Served.Ask} */
export async function act(name, given = {}) {
  school.busy = name
  school.trouble = null
  show()
  const answer = await ask(name, given)
  school.busy = ''
  if (answer.closed) school.closed = true
  else if (!answer.ok) school.trouble = answer.trouble
  await asking
  await refresh()
  show()
  return answer.ok ? answer.result : null
}

/** What an AI wants to do and only the person may allow. It can be answered here as well as on the desk. */
export async function hearQuestions() {
  const answer = await ask('list_requests')
  if (answer.ok) school.questions = answer.result.requests
  else if (answer.closed) school.closed = true
  else school.trouble = answer.trouble
  show()
}

export async function reply(question, yes) {
  school.questions = school.questions.filter(other => other.id !== question.id)
  if (question.do === 'train_words') Object.assign(school, { asking: false, writer: yes ? 'ai' : school.writer })
  await act('answer_request', { id: question.id, yes })
}

/** One more attempt with the same pictures. */
export async function again() {
  const made = await act('train_again', { training: school.data.id })
  if (made) await start(made.training)
}

export const kept = data => data.pictures.filter(picture => picture.kept)
export const pictureAt = (data, picture, width) => `/underlight/training/${data.id}/picture/${picture.file}?width=${width}`
export const drawnAt = (data, file, width) => `/underlight/training/${data.id}/drawn/${file}?width=${width}`
