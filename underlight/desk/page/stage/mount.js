import { h } from '../dom.js'
import { act, fetchFirst, lift, sendOrKeep } from '../actions.js'
import { ask, say } from '../server.js'
import { desk, show, top, view } from '../state.js'
import { lacking } from '../lack.js'
import { size } from '../tasks.js'
import { stage } from './stage.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('page.css', import.meta.url).href }))

let element = null, sheet = '', written = '', writer = ''

/** The table shows the stage while it is up, whatever happens to the sheet under it. */
export const staged = () => element

/** A grey picture is a stage. So is what was drawn from one, and it leads back there. */
export const stageOf = version => version?.settings.stage ?? null
const isBare = version => Boolean(stageOf(version)) && !version.card

/** `seen` is a stage that lies nowhere yet, such as the view of a 3D model. It gets a sheet of its own once something on it is moved, and leaving it leads back. */
export async function setUp(from = '', version = '', seen = null) {
  const given = seen ?? await act('open_stage', { sheet: from, version }), back = seen && desk.sheet?.id
  if (!given) return
  Object.assign(desk, { open: '', turning: false, connecting: false })
  sheet = from
  writer = given.written_by
  written = JSON.stringify(given.stage)
  let saving = Promise.resolve(), own = !from && !seen
  const keep = made => saving = saving.then(async () => {
    const kept = await act('keep_stage', { stage: made, sheet, ...!sheet && given.title && { title: given.title } })
    if (!kept) return
    written = JSON.stringify(made)
    if (sheet !== kept.sheet) { sheet = kept.sheet; await lift(sheet) }
  })
  const card = desk.cards.find(card => card.id === given.card), kindOf = model => card.models.find(one => one.id === (model || given.model))
  element = stage({
    given, words: given.idea, prompt: given.prompt, say, keep, heard: show,
    away() { putAway(); if (back && desk.sheet?.id !== back) lift(back) },
    strength: { ...given.strength }, models: given.models.length > 1 && { all: given.models, now: given.model, held: given.model_held },
    press(model) { const lack = lacking(kindOf(model)); return { says: lack?.bytes ? say('desk.first.fetch', { size: size(lack.bytes) }) : say('desk.draw') } },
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
    async draw({ stage: made, words, prompt, strength, model }) {
      await keep(made)
      const kind = kindOf(model), lack = lacking(kind), wanted = { idea: words, card: given.card, sheet, model, settings: strength === null ? {} : { strength } }
      const [name, asked] = prompt ? ['take_answer', { ...wanted, answer: `PROMPT: ${prompt}\nBY: ${writer}`, written_for: kind.id }] : ['draw', wanted]
      // words this model cannot read are no reason for a download, and the server says what helps
      if (lack && (prompt || !kind.reads?.length || !NOT_LATIN.test(words))) return fetchFirst(lack.model, asked, name)
      await sendOrKeep(name, asked)
      if (!desk.trouble) putAway()
    }
  })
  /** Until somebody has put something on it, an AI begins with an empty stage. */
  const standing = () => { const { stage: made } = element.said(); return own && !made.held?.length ? {} : made }
  desk.speaks = {
    said: () => Boolean(element?.said().words), does: say('stage.set_up'),
    async letter() { const { words: idea, model } = element.said(); return act('write_stage_letter', { idea, model, stage: standing() }) },
    async answered(answer) {
      const taken = await act('take_stage_answer', { answer, idea: element.said().words, sheet, stage: standing() })
      if (!taken) return
      const now = await act('open_stage', { sheet: taken.sheet, version: taken.version })
      if (!now || !element) return
      own = false
      written = JSON.stringify(now.stage)
      writer = taken.written_by
      element.take(now, taken.prompt)
      Object.assign(desk, { connecting: false, letterOut: false })
      if (sheet !== taken.sheet) { sheet = taken.sheet; await lift(sheet) }
      show()
    }
  }
  document.body.classList.add('staging')
  show()
}
const NOT_LATIN = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]/

function putAway() {
  element = desk.speaks = null
  document.body.classList.remove('staging')
  show()
}

/** What the person's AI set meanwhile comes onto the stage at once, and a picture that begins takes its place. */
let asked = ''
view(async () => {
  element?.toggleAttribute('aside', desk.connecting || document.body.classList.contains('noted'))
  element?.pressed()
  if (!element || desk.sheet?.id !== sheet) return
  if (['waiting', 'drawing'].includes(top()?.state)) return putAway()
  const newest = desk.sheet.versions.findLast(stageOf), now = newest && JSON.stringify(newest.settings.stage)
  if (!now || now === written || now === asked || newest.touched.includes('stage') && !newest.touched.includes('blender')) return
  asked = now
  const { ok, result } = await ask('open_stage', { sheet, version: newest.id })
  if (ok && element) { written = JSON.stringify(result.stage); element.take(result, result.prompt) }
})

/** A stage that an AI sets up while nothing is in the hand stands on the table at once. */
const IN_HAND = ['open', 'hand', 'turning', 'connecting', 'bringing', 'unsent', 'sending', 'firstStart'], JUST_NOW = 20000
let coming = false
export async function standsNew(its) {
  const newest = its.versions.at(-1)
  if (element || !isBare(newest) || newest.touched.includes('stage') || Date.now() - Date.parse(newest.made_at) > JUST_NOW) return
  if (document.body.classList.contains('tooled') || IN_HAND.some(name => desk[name])) return
  if (coming) return
  coming = true
  await lift(its.id)
  if (!element) await setUp(its.id, newest.id)
  coming = false
}
