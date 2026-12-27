import { h } from '../dom.js'
import { act, fetchFirst, lift, sendOrKeep, tellOf } from '../actions.js'
import { ask, say, size } from '../server.js'
import { desk, isBare, nameOf, pictureAt, refused, show, top, view } from '../state.js'
import { lacking } from '../lack.js'
import { inUse } from '../hand.js'
import { begun } from '../begun.js'
import { stage } from './stage.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('page.css', import.meta.url).href }))

let element = null, sheet = '', written = '', writer = '', newest = ''

/** The table shows the stage while it is up, whatever happens to the sheet under it. */
export const staged = () => element
/** The sheet it is written down on, empty while it lies nowhere. */
export const stagedOn = () => element ? sheet : ''

/** A grey picture is a stage. So is what was drawn from one, and it leads back there. */
export const stageOf = version => version?.settings.stage ?? null

/** `seen` is a stage that lies nowhere yet, such as the view of a 3D model. It gets a sheet of its own once something on it is moved, and leaving it leads back. `entry` is a card that opens the stage at a beginning of its own. What was begun with it goes on with it. */
export async function setUp(from = '', version = '', seen = null, entry = null) {
  let work = begun('staged', from || entry?.id || '')
  const { had } = work
  entry ??= desk.cards.find(card => card.begins && card.id === had?.entry) ?? null
  const given = seen ?? await act('open_stage', { sheet: from, version, ...entry && !from && { begins: entry.begins } }), back = seen && desk.sheet?.id
  if (!given) return
  Object.assign(desk, { open: '', turning: false, connecting: false })
  const beside = had?.beside ?? (entry && top()?.picture && top().state === 'done' && !isBare(top()) ? { say: say('stage.take_pose.here'), of: nameOf(desk.sheet.id, top().id), src: pictureAt(nameOf(desk.sheet.id, top().id), top().picture, 160) } : null)
  sheet = from
  writer = given.written_by
  written = JSON.stringify(given.stage)
  newest = given.newest ?? ''
  lost = lostNow()?.id
  // everything else on the stage is written down as it is moved
  let saving = Promise.resolve(), own = !from && !seen
  let mine = null
  const keep = made => saving = saving.then(async () => {
    for (;;) {
      const kept = await act('keep_stage', { stage: made, sheet, since: newest, ...!sheet && given.title && { title: given.title } })
      if (!kept) return null
      if (kept.newer) {
        const { ok, result } = await ask('open_stage', { sheet, version: kept.version })
        if (!ok) return null
        takeIn(mine, result, kept.version)
        made = mine.said().stage
        continue
      }
      written = JSON.stringify(made)
      newest = kept.version
      if (sheet !== kept.sheet) await liesOn(kept.sheet)
      return made
    }
  })
  const begins = () => { const { words, prompt } = mine.said(); work.keep({ words, prompt, entry: entry?.id ?? '', beside }) }
  /** What was begun belongs to the sheet as soon as there is one. */
  const liesOn = id => {
    work.keep(null)
    work = begun('staged', sheet = id)
    begins()
    // whoever left the stage meanwhile stays where they are
    return element === mine ? lift(id) : null
  }
  const card = desk.cards.find(card => card.id === given.card), kindOf = model => card.models.find(one => one.id === (model || given.model))
  desk.stage = element = mine = stage({
    given, words: had?.words ?? (given.idea || entry && desk.next || ''), name: (entry ?? desk.cards.find(one => !one.begins && Object.values(one.takes).includes('stage'))).name, begun: entry && { words: say(`card.${entry.id}.words`), beside },  prompt: had?.prompt ?? given.prompt, say, keep, heard() { begins(); show() },
    async away() { await saving; putAway(); if (back && desk.sheet?.id !== back) lift(back) },
    strength: { ...given.strength }, models: { all: given.models, now: given.model, held: given.model_held },
    press(model) { const lack = lacking(kindOf(model)); return { says: lack?.bytes ? say('desk.first.fetch', { size: size(lack.bytes) }) : say('desk.draw') } },
    more: desk.offers.has('open_in_blender') && given.blender ? [{ say: say('stage.blender'), told: say('stage.in_blender'), act: () => act('open_in_blender', { sheet }) }] : [],
    async takePose(file) {
      if (typeof file === 'string') return posed(file)
      const form = new FormData()
      form.append('image', file, file.name)
      form.append('subfolder', 'underlight')
      form.append('type', 'input')
      const answer = await fetch('/api/upload/image', { method: 'POST', body: form })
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
      writer = taken.written_by
      takeIn(element, { ...now, prompt: taken.prompt }, taken.version)
      Object.assign(desk, { connecting: false, letterOut: false })
      if (sheet !== taken.sheet) await liesOn(taken.sheet)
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

/** The sheet on the table when it holds a stage that was begun with this card and is not drawn yet. */
export function unfinished(card) {
  const work = desk.sheet && isBare(top()) && stageOf(top()) && begun('staged', desk.sheet.id).had
  return work && work.entry === (card.begins ? card.id : '') ? desk.sheet.id : ''
}
const NOT_LATIN = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]/

/** What somebody else set comes onto the stage; what the hand moved meanwhile stays. */
function takeIn(stage, given, version) {
  written = JSON.stringify(given.stage)
  newest = version
  stage.take(given, given.prompt)
}

function putAway() {
  element = desk.stage = desk.speaks = null
  document.body.classList.remove('staging')
  show()
}

/** A save in Blender that did not arrive. The stage lies over the sheet where that is written, so it is said beside it, and is gone with the next save that arrives. */
const lostNow = () => { const last = desk.sheet?.versions.at(-1); return last?.state === 'failed' && last.touched.includes('blender') ? last : undefined }
let lost
function sayLost() {
  const now = lostNow()
  if (now?.id === lost) return
  lost = now?.id
  if (now || desk.trouble?.code === 'not_from_blender') desk.trouble = now?.trouble ?? null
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
  sayLost()
  const last = desk.sheet.versions.findLast(stageOf), now = last && JSON.stringify(last.settings.stage)
  if (!now || now === written || now === asked || last.id === newest || last.touched.includes('stage') && !last.touched.includes('blender')) return
  asked = now
  const answer = await ask('open_stage', { sheet, version: last.id })
  if (!answer.ok) refused(answer)
  else if (element && last.id !== newest) takeIn(element, answer.result, last.id)
})

/** A stage that an AI sets up while the table is free stands there at once. */
const JUST_NOW = 20000
let coming = false
export async function standsNew(its) {
  const newest = its.versions.at(-1)
  if (element || !isBare(newest) || newest.touched.includes('stage') || Date.now() - Date.parse(newest.made_at) > JUST_NOW) return
  if (inUse()) {
    if (its.id !== desk.sheet?.id) tellOf(nameOf(its.id, newest.id)), show()
    return
  }
  if (coming) return
  coming = true
  await lift(its.id)
  if (!element) await setUp(its.id, newest.id)
  coming = false
}
