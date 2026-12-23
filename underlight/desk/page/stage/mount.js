import { h } from '../dom.js'
import { act, fetchFirst, lift, sendOrKeep } from '../actions.js'
import { ask, say, size } from '../server.js'
import { desk, isBare, nameOf, pictureAt, show, top, view } from '../state.js'
import { lacking } from '../lack.js'
import { inHand } from '../hand.js'
import { begun } from '../begun.js'
import { stage } from './stage.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('page.css', import.meta.url).href }))

let element = null, sheet = '', written = '', writer = ''

/** The table shows the stage while it is up, whatever happens to the sheet under it. */
export const staged = () => element
/** The sheet it is written down on, empty while it lies nowhere. */
export const stagedOn = () => element ? sheet : ''

/** A grey picture is a stage. So is what was drawn from one, and it leads back there. */
export const stageOf = version => version?.settings.stage ?? null

/** `seen` is a stage that lies nowhere yet, such as the view of a 3D model. It gets a sheet of its own once something on it is moved, and leaving it leads back. `entry` is a card that opens the stage at a beginning of its own. */
export async function setUp(from = '', version = '', seen = null, entry = null) {
  const given = seen ?? await act('open_stage', { sheet: from, version, ...entry && { begins: entry.begins } }), back = seen && desk.sheet?.id
  if (!given) return
  Object.assign(desk, { open: '', turning: false, connecting: false })
  const beside = entry && top()?.picture && top().state === 'done' && !isBare(top()) ? { say: say('stage.take_pose.here'), of: nameOf(desk.sheet.id, top().id), src: pictureAt(nameOf(desk.sheet.id, top().id), top().picture, 160) } : null
  sheet = from
  writer = given.written_by
  written = JSON.stringify(given.stage)
  // everything else on the stage is written down as it is moved
  const work = begun('staged', from || entry?.id || '')
  let saving = Promise.resolve(), own = !from && !seen
  const keep = made => saving = saving.then(async () => {
    const kept = await act('keep_stage', { stage: made, sheet, ...!sheet && given.title && { title: given.title } })
    if (!kept) return
    written = JSON.stringify(made)
    if (sheet !== kept.sheet) { sheet = kept.sheet; await lift(sheet) }
  })
  const card = desk.cards.find(card => card.id === given.card), kindOf = model => card.models.find(one => one.id === (model || given.model))
  desk.stage = element = stage({
    given, words: work.had?.words ?? (given.idea || entry && desk.next || ''), begun: entry && { title: entry.name, words: say(`card.${entry.id}.words`), beside },  prompt: work.had?.prompt ?? given.prompt, say, keep, heard() { const { words, prompt } = element.said(); work.keep({ words, prompt }); show() },
    away() { putAway(); if (back && desk.sheet?.id !== back) lift(back) },
    strength: { ...given.strength }, models: { all: given.models, now: given.model, held: given.model_held },
    press(model) { const lack = lacking(kindOf(model)); return { says: lack?.bytes ? say('desk.first.fetch', { size: size(lack.bytes) }) : say('desk.draw') } },
    more: desk.offers.has('open_in_blender') && given.blender ? [{ say: say('stage.blender'), told: say('stage.in_blender'), act: () => act('open_in_blender', { sheet }) }] : [],
    async takePose(file) {
      if (typeof file === 'string') return posed(file)
      const form = new FormData()
      form.append('image', file, file.name)
      form.append('subfolder', 'underlight')
      form.append('type', 'input')
      const answer = await fetch('/upload/image', { method: 'POST', body: form })
      if (!answer.ok) return null
      const { subfolder, name } = await answer.json()
      return posed(`${subfolder}/${name}`)
    },
    async draw({ stage: made, words, prompt, strength, model }) {
      await keep(made)
      const kind = kindOf(model), lack = lacking(kind), wanted = { idea: words, card: given.card, sheet, model, settings: strength === null ? {} : { strength } }
      const [name, asked] = prompt ? ['take_answer', { ...wanted, answer: `PROMPT: ${prompt}\nBY: ${writer}`, written_for: kind.id }] : ['draw', wanted]
      // words this model cannot read are no reason for a download, and the server says what helps
      if (lack && (prompt || !kind.reads?.length || !NOT_LATIN.test(words))) return fetchFirst(lack.model, asked, name)
      await sendOrKeep(name, asked)
      if (desk.trouble) return
      work.keep(null)
      putAway()
    }
  })
  /** Until somebody has put something on it, an AI begins with an empty stage. */
  const standing = () => { const { stage: made } = element.said(); return own && !made.held?.length ? {} : made }
  if (entry) desk.next = ''
  desk.speaks = {
    bring: file => element?.poseFrom(file),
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

  async function posed(picture) {
    let found
    do found = await act('take_pose', { picture })
    while (found && !found.ready && element)
    return found
  }
}
const NOT_LATIN = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]/

function putAway() {
  element = desk.stage = desk.speaks = null
  document.body.classList.remove('staging')
  show()
}

/** What the person's AI set meanwhile comes onto the stage at once, and a picture that begins takes its place. */
let asked = ''
view(async () => {
  if (element && !desk.stage) return putAway()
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
  if (inHand() || IN_HAND.some(name => desk[name])) return
  if (coming) return
  coming = true
  await lift(its.id)
  if (!element) await setUp(its.id, newest.id)
  coming = false
}
