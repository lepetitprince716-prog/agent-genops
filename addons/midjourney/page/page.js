import { h } from '/underlight/page/dom.js'
import { ask, say, spoken, told } from '/underlight/page/server.js'
import { act, draw, lift, wanted } from '/underlight/page/actions.js'
import { dials, set, switches, valueOf } from '/underlight/page/dials.js'
import { allTold, turn } from '/underlight/page/live.js'
import { act as sign } from '/underlight/page/sign.js'
import { desk, drawnFromWords, model, show, top, turnedSince } from '/underlight/page/state.js'

const SITE = 'https://www.midjourney.com/imagine', WORKSHOP = 'https://github.com/lepetitprince716-prog/agent-genops/tree/main/midjourney'
let read = null, asked = '', soon, busy = false, byHand = '', wrong = null

const values = () => Object.fromEntries([...dials(), ...switches()].map(({ id }) => [id, valueOf(id)]))
const waits = () => top()?.state === 'yours'
const raw = () => { const version = top(), since = turnedSince(version); return desk.prompt ?? since.prompt?.to ?? (since.idea?.to ?? version?.prompt ?? '') }
const field = () => document.getElementById('prompt')

const given = (held = [...Object.keys(desk.touched), ...desk.model ? ['model'] : []]) => ({ prompt: raw(), model: model(), settings: values(), held })

/** The prompt with the values of the rulers in it, and what the check says about it. Midjourney hears nothing of this. */
function learn() {
  if (!waits()) return
  const its = given(), key = JSON.stringify([its, spoken()])
  if (key === asked) return
  asked = key
  clearTimeout(soon)
  soon = setTimeout(async () => {
    const answer = await ask('midjourney_reads', its)
    if (key !== asked || !answer.ok) return
    read = { key, ...answer.result }
    show()
  }, 90)
}
const fresh = () => read?.key === asked

export const written = () => waits() && document.activeElement !== field() && fresh() ? read.prompt : undefined

/** A parameter that somebody wrote into the prompt moves its ruler. */
document.addEventListener('change', async event => {
  if (event.target.id !== 'prompt' || !waits() || desk.card?.id !== 'midjourney') return
  const now = values(), answer = await ask('midjourney_reads', given([]))
  if (!answer.ok) return
  const { settings, model: named } = answer.result, moved = Object.fromEntries(Object.entries(settings).filter(([name, value]) => name in now && value !== now[name]))
  if (Object.keys(moved).length || named !== model()) set(moved, named === model() ? desk.model : named)
})

export function press() {
  learn()
  const version = top()
  if (!version) return { says: say('card.midjourney.begins'), go: () => desk.words.trim() ? draw() : document.getElementById('words')?.focus() }
  if (waits()) return { says: say(version.settings.copied_at && !desk.unsent ? 'midjourney.copy_again' : 'midjourney.copy'), go: copy, off: busy || !fresh() }
  if (version.state !== 'done') return {}
  return desk.unsent ? { says: say('card.midjourney.begins'), go: draw } : { says: say('midjourney.another'), go: () => chosen.click() }
}

/** The person takes the prompt with them. Pasting and sending it is theirs. */
async function copy() {
  const words = read.prompt
  busy = true
  byHand = ''
  try {
    await navigator.clipboard.writeText(words)
    window.open(SITE, '_blank', 'noopener')
  } catch {
    byHand = words
  }
  if (desk.unsent) {
    await allTold()
    const made = await act('draw', wanted())
    if (made) { desk.unsent = false; await lift(made.sheet) }
  }
  if (!desk.trouble) await act('midjourney_copied', { sheet: desk.sheet.id, version: top().id })
  busy = false
  show()
}

const chosen = h('input', { type: 'file', accept: '.png,.jpg,.jpeg,.webp', hidden: true, onchange: () => { if (chosen.files[0]) takeIn(chosen.files[0]); chosen.value = '' } })
document.body.append(chosen)

/** A picture that is dropped or pasted while a sheet waits for one belongs to it. */
export async function bring(file) {
  if (!waits() || !/^image\//.test(file.type)) return false
  await takeIn(file)
  return true
}

async function takeIn(file) {
  const { id: version } = top(), sheet = desk.sheet.id
  busy = true
  wrong = null
  show()
  try {
    const form = new FormData()
    form.append('image', file, file.name || 'picture.png')
    form.append('subfolder', 'underlight')
    form.append('type', 'input')
    const { subfolder, name } = await (await fetch('/upload/image', { method: 'POST', body: form })).json()
    const answer = await ask('midjourney_take_in', { sheet, version, file: `${subfolder}/${name}` })
    wrong = answer.ok ? null : answer.trouble
    if (answer.ok) await lift(sheet)
  } catch {
    desk.closed = true
  }
  busy = false
  byHand = ''
  show()
}

function mend(better) {
  desk.prompt = better
  turn({ prompt: better })
}

const when = stamp => new Intl.DateTimeFormat(spoken(), { month: 'long', day: 'numeric', hour: 'numeric', minute: '2-digit' }).format(new Date(stamp))

export function about() {
  const version = top(), sent = waits() && !desk.unsent && version.settings.copied_at
  if (version && !waits()) return wrong ? { key: wrong, make: () => [h('p', { class: 'line bad', role: 'alert' }, told(wrong).say)] } : null
  return {
    key: [version?.id, sent, waits() && read?.found, byHand, wrong],
    make: () => [
      h('p', { class: 'line' }, sent ? say('midjourney.sent', { when: when(sent) }) : say('midjourney.first')),
      wrong && h('p', { class: 'line bad', role: 'alert' }, told(wrong).say),
      byHand && h('p', { class: 'line' }, say('midjourney.by_hand')), byHand && h('textarea', { class: 'letter', readOnly: true, rows: 3, lang: 'en', 'aria-label': say('midjourney.by_hand'), onfocus: event => event.target.select() }, byHand),
      ...(waits() && read?.found || []).map(one => h('div', { class: 'row' }, h('p', { class: `line ${one.wrong ? 'bad' : 'quiet'}`, ...one.wrong && { role: 'alert' } }, one.say), one.better && sign('pen', say('midjourney.fix'), { onclick: () => mend(one.better) }))),
      waits() && h('p', { class: 'line quiet' }, h('a', { href: WORKSHOP, target: '_blank', rel: 'noreferrer' }, say('midjourney.drive')))
    ]
  }
}

export const paper = () => ({ key: busy, make: () => [h('p', {}, say(busy && !byHand ? 'desk.arriving' : 'midjourney.place')), h('p', {}, say('midjourney.place.how')), sign('image', say('midjourney.place.pick'), { onclick: () => chosen.click() })] })

export function ratio() {
  const [width, height] = String((drawnFromWords(top()) ?? !top()) && valueOf('ar') || '').split(':').map(Number)
  return width / height || 0
}
