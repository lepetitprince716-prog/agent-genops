import { composes, h } from '/underlight/page/dom.js'
import { ask, say, spoken, told } from '/underlight/page/server.js'
import { act, lift, reply, wanted } from '/underlight/page/actions.js'
import { dials, said, valueOf } from '/underlight/page/dials.js'
import { allTold } from '/underlight/page/live.js'
import { act as sign } from '/underlight/page/sign.js'
import { desk, model, show, top } from '/underlight/page/state.js'

const CARD = 'novelai', SITE = 'https://novelai.net'
let known = null, read = '', asked = '', soon, busy = false, wrong = null

const values = () => Object.fromEntries([...dials(), ...said()].map(({ id }) => [id, valueOf(id)]))
const going = () => ['waiting', 'drawing'].includes(top()?.state)
const waiting = () => desk.questions.find(answers)

/** The question of an AI about the picture that lies here is answered by the button that says what it costs. */
export const answers = ({ do: does, given }) => does === 'novelai_draw' && given.sheet === desk.sheet?.id && top()?.state === 'yours'

/** What the picture as it is turned now would cost. The service is not asked for it. */
function learn(again = false) {
  const given = { model: model(), settings: values() }, key = JSON.stringify([given, top()?.id, top()?.state])
  if (key === asked && !again) return
  asked = key
  clearTimeout(soon)
  soon = setTimeout(async () => {
    const answer = await ask('novelai_says', given)
    if (key !== asked || !answer.ok) return
    known = answer.result
    read = key
    show()
  }, known && !again ? 60 : 0)
}

export function press() {
  learn()
  if (going()) return {}
  if (!known) return { says: say('desk.draw'), off: true }
  if (!known.key) return { says: say('novelai.key.keep'), go: keep, off: busy || !typed.value.trim() }
  const { cost, short, account } = known, fresh = !top() || top().state === 'yours' || desk.unsent
  return { says: say(`novelai.${fresh ? 'draw' : 'again'}${cost ? '.about' : ''}`, { anlas: cost }), off: busy || short || !account?.active || read !== asked || !top() && !desk.words.trim(), go: () => begin(cost, fresh) }
}

/** One press, one picture. A script that presses by itself has no hand behind it. */
async function begin(cost, fresh) {
  if (busy || navigator.userActivation && !navigator.userActivation.isActive) return
  busy = true
  show()
  try {
    const its = top()?.state === 'yours' && !desk.unsent ? { sheet: desk.sheet.id, version: top().id } : await laidOut(fresh)
    if (its) await act('novelai_draw', { ...its, told: cost })
  } finally {
    busy = false
    learn(true)
    show()
  }
}

async function laidOut(fresh) {
  await allTold()
  if (!fresh && !desk.sheet) return null
  const made = await act('draw', fresh ? wanted() : { idea: top().idea, card: CARD, sheet: desk.sheet.id, once_more: true })
  if (!made) return null
  desk.unsent = desk.turning = false
  await lift(made.sheet)
  return made
}

const typed = h('input', { type: 'password', class: 'secret', id: 'novelai-key', autocomplete: 'off', spellcheck: false, placeholder: 'pst-', oninput: () => { wrong = null; show() },
  onkeydown: event => { if (event.key === 'Enter' && !composes(event)) { event.preventDefault(); keep() } } })

/** Not through `act`, which keeps what was sent for a second try. */
async function keep() {
  if (busy || !typed.value.trim()) return
  busy = true
  show()
  const answer = await ask('novelai_keep_key', { typed: typed.value })
  busy = false
  wrong = answer.ok ? null : answer.trouble
  if (answer.ok) typed.value = ''
  learn(true)
  show()
}

async function change(name) {
  const answer = await ask(name)
  wrong = answer.ok ? null : answer.trouble
  learn(true)
  show()
}

const trouble = () => wrong ?? (top()?.state === 'yours' ? top().trouble : null)

export function about() {
  const version = top(), question = waiting(), its = trouble()
  return {
    key: [known, going(), version?.id, version?.state, version?.settings.anlas, its, question?.id, desk.turning, busy],
    make: () => [
      its && h('p', { class: 'line bad', role: 'alert' }, told(its).say),
      question && h('div', { class: 'row' }, h('p', { class: 'line' }, say('novelai.asks_you', { who: question.who || desk.guest.who || say('desk.my_ai') })), sign('back', say('desk.never_mind'), { onclick: () => reply(question, { yes: false }) })),
      going() ? h('p', { class: 'line quiet', role: 'status' }, say('novelai.under_way')) : known && !known.key ? key() : known && balance(version)
    ]
  }
}

const key = () => h('div', { class: 'beyond' },
  h('p', { class: 'line' }, say('novelai.goes_there')),
  h('label', { for: 'novelai-key' }, say('novelai.key')), typed,
  h('p', { class: 'line quiet' }, say('novelai.key.where'), ' ', h('a', { href: SITE, target: '_blank', rel: 'noreferrer' }, say('novelai.key.site')), h('br'), say(known.locked ? 'novelai.key.locked' : 'novelai.key.held')))

function balance(version) {
  const { account } = known, left = account && [
    account.active ? say('novelai.left.at', { anlas: account.anlas.toLocaleString(spoken()) }) : say('novelai.no_plan'),
    account.used_up ? say('novelai.used_up') : account.allowance !== null && model() !== 'v4_5' && say('novelai.allowance', { percent: account.allowance })
  ].filter(Boolean).join(' · ')
  const mine = desk.turning || !version, took = version?.state === 'done' && Number.isFinite(version.settings.anlas) && say('novelai.took', { anlas: version.settings.anlas })
  return h('div', { class: 'beyond' },
    !took && !desk.turning && h('p', { class: 'line quiet' }, say('novelai.goes_there')),
    known.short && account?.active && h('p', { class: 'line bad' }, say('trouble.novelai_no_anlas')),
    h('div', { class: 'row quiet' }, h('p', {}, [took, left].filter(Boolean).join(' · ')), mine && sign('undo', say('novelai.ask_again'), { onclick: () => change('novelai_ask_again') }), mine && sign('close', say('novelai.key.forget'), { onclick: () => change('novelai_forget_key') })))
}

export const paper = () => ({ key: '', make: () => [h('p', {}, say('desk.blank.paper'))] })
