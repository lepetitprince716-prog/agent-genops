import { put } from '/underlight/fonts/speaks.js'
import { $, putWordsWith } from './dom.js'
import { ask, broken, hear, listen, offered, speak, spoken, unread } from './server.js'
import { desk, followTop, isWall, nameOf, onlyWords, rest, show, top, view } from './state.js'
import { flip, lay, lift, received, settled, tellOf } from './actions.js'
import { follow, watch } from './live.js'
import { askAgain } from './rulers.js'
import './grain.js'
import './top.js'
import './first.js'
import './table.js'
import { goesOn } from './going.js'
import { openPage } from './soon.js'
import { inUse } from './hand.js'
import { atFeed, belongsToFeed, wantsTable } from './at_feed.js'
import { take, takeAgain } from './taking.js'
import './envelopes.js'
import './beside.js'
import './work.js'
import './seen.js'
import './tasks.js'
import './drawer.js'
import './training/mount.js'
import './workshop/mount.js'
import { people } from './cast/cast.js'
import { relight } from './light.js'
import { drawPens } from './pens.js'
import './skins/seen.js'
import { standsNew } from './stage/mount.js'
import { given as lookGiven, heard as lookHeard } from './themes/look.js'

putWordsWith(put)

/** Two questions at once may be answered in the other order. Only the newest one says what lies on the desk. */
let openings = 0

async function open() {
  const mine = ++openings
  const asked = new URLSearchParams(location.search).get('language')
  const soon = openPage({ sheet: location.hash.slice(1) || desk.sheet?.id || '', language: asked ?? '' }), answer = await soon.page
  if (mine !== openings) return
  if (!answer.ok) {
    const wanted = asked ?? navigator.language
    if (!answer.closed && !spoken() && !await speak(wanted)) return unread(wanted)
    desk.closed = Boolean(answer.closed)
    desk.trouble = answer.closed ? null : answer.trouble
    document.body.classList.remove('opening')
    return show()
  }
  const page = answer.result
  const offers = await (soon.offers ?? offered())
  if (mine !== openings) return
  // the names of the cards came in the language that was asked in
  const other = page.language !== (spoken() || navigator.language)
  if (!await speak(page.language) && !spoken()) return unread(page.language)
  if (!offers && !desk.opened) {
    desk.trouble = broken()
    document.body.classList.remove('opening')
    return show()
  }
  if (offers) {
    desk.offers = offers
    if (desk.trouble?.code === 'answer_broken') desk.trouble = null
  }
  if (page.sheet) desk.heard[page.sheet.id] = page.sheet
  // what lies on the table without being asked for is only what waits for the person; everything else lies in the feed
  const asks = location.hash.slice(1) || desk.sheet?.id, its = page.sheet?.versions.find(({ id }) => id === page.sheet.now)
  if (page.sheet && asks !== page.sheet.id && !wantsTable(its)) page.sheet = null
  if (!desk.opened) Object.assign(desk, { cards: page.cards }), takeAgain(page.sheet)
  Object.assign(desk, {
    opened: true, closed: false, language: page.language, depth: page.depth, firstStart: page.first_start && desk.offers.has('propose_setup'),
    cards: page.cards, card: page.cards.find(card => card.id === (desk.card?.id ?? new URLSearchParams(location.search).get('card')) && onlyWords(card)) ?? page.cards.find(onlyWords),
    circle: page.circle, light: page.light, lettering: page.lettering, models: page.models, guest: { ...page.guest, came: Boolean(page.guest.doing) }, asks: Object.fromEntries((page.asks ?? []).map(ask => [ask.id, ask])), sheets: page.sheets, sheet: received(page.sheet), waiting: page.waiting, tasks: Object.fromEntries(page.tasks.map(task => [task.id, task])),
    progress: Object.fromEntries(page.drawing.map(job => [nameOf(job.sheet, job.version), { share: job.share, expected: job.expected, since: Date.now(), began: job.share }]))
  })
  lookGiven(page.look)
  if (belongsToFeed(top())) desk.sheet = null
  followTop()
  follow()
  await Promise.all([askQuestions(), people()])
  document.body.classList.remove('opening')
  show()
  takeCard()
  if (other) learnCards()
}

/** `?card=circle_it#<sheet>` takes that card for the picture on top. It then leaves the address, so that the same address works once more. */
function takeCard() {
  const address = new URL(location), card = desk.cards.find(card => card.id === address.searchParams.get('card'))
  if (!card) return
  address.searchParams.delete('card')
  history.replaceState(null, '', address)
  if (!onlyWords(card)) take(card.id)
}

/** A finished picture tells how long this computer takes; a model that arrived or was chosen may be the one to draw with. */
async function learnCards() {
  const then = openings, answer = await ask('open_page', { sheet: desk.sheet?.id ?? '', language: desk.language })
  if (!answer.ok || then !== openings) return
  desk.cards = answer.result.cards
  desk.card = desk.cards.find(card => card.id === desk.card?.id) ?? desk.cards.find(onlyWords)
  show()
}

async function askQuestions() {
  const answer = await ask('list_requests')
  if (answer.ok) desk.questions = answer.result.requests
  show()
}

desk.learnCards = learnCards

hear('open', () => { if (desk.closed || !desk.opened) open() })
hear('close', () => { desk.closed = true; show() })
hear('addons', () => open())
hear('cast', people)
hear('busy', busy => { if (busy !== desk.busy) { desk.busy = busy; show() } })
hear('request', ({ request }) => { desk.answered = request.state; settled(request); askQuestions() })
/** What begins now is seen there without being told of. */
const inFeed = () => atFeed() && !desk.open && !document.querySelector('dialog[open]')
hear('sheet', ({ sheet }) => {
  const known = desk.sheets.find(other => other.id === sheet.id)
  const newest = sheet.versions.at(-1)
  const isNew = desk.newest?.[sheet.id] !== newest?.id, begun = isNew && ['waiting', 'yours'].includes(newest?.state)
  desk.newest = { ...desk.newest, [sheet.id]: newest?.id }
  desk.heard[sheet.id] = sheet
  rest(sheet)
  if (sheet.id === desk.sheet?.id) lay(sheet)
  else if (begun && !desk.sending && (inFeed() || !desk.sheet && !inUse()) && !wantsTable(newest)) show()
  else if (begun && !desk.sending && (inUse() || desk.sheet)) { tellOf(nameOf(sheet.id, newest.id)); show() }
  else if (begun && !desk.sending) lay(sheet)
  else if (!known || newest?.state === 'done') show()
  if (isNew) standsNew(sheet)
  if (isNew && !desk.model && newest?.card === desk.card?.id && newest.choice && newest.choice !== desk.card.model) learnCards()
  if (newest?.state === 'done' && desk.finished !== nameOf(sheet.id, newest.id)) { desk.finished = nameOf(sheet.id, newest.id); learnCards() }
})
for (const kind of ['progress', 'preview']) hear(kind, told => {
  const name = nameOf(told.sheet, told.version)
  desk.closed = false
  desk.progress[name] = goesOn(desk.progress[name], told)
  show()
})
hear('task', ({ task }) => { desk.tasks[task.id] = task; show(); if (task.state === 'done') learnCards() })
hear('trouble', ({ trouble }) => { desk.trouble = trouble; show() })
hear('settings', ({ settings }) => {
  const chosen = settings.desk ?? {}
  lookHeard(settings)
  if (settings.models?.base !== desk.base) { desk.base = settings.models?.base; learnCards() }
  desk.waiting = chosen.waiting ?? null
  if (settings.cards?.at_once !== desk.atOnce) { desk.atOnce = settings.cards?.at_once; askAgain() }
  desk.depth = chosen.depth ?? desk.depth
  if (chosen.language && desk.opened && chosen.language !== spoken() && !location.search.includes('language=')) return open()
  show()
})

/** An empty slip shows a caret, so what is typed goes there without a touch first. */
addEventListener('keydown', event => {
  const on = document.activeElement, letter = event.key.length === 1 && event.key !== ' ' && !(atFeed() && /[1-4]/.test(event.key)) || event.key === 'Process'
  if (!letter || event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || isWall(top()) || on !== document.body && !on?.closest('#bags')) return
  const slip = [...document.querySelectorAll('#work .slip.empty textarea')].find(text => text.checkVisibility())
  slip?.focus({ preventScroll: true })
})
addEventListener('hashchange', () => { const id = location.hash.slice(1); if (id && id !== desk.sheet?.id) lift(id) })
addEventListener('keydown', event => {
  if (event.target.closest('input, textarea, select, dialog, [role=radiogroup]') || event.altKey || event.ctrlKey || event.metaKey) return
  if (event.key === 'ArrowLeft') flip(-1)
  if (event.key === 'ArrowRight') flip(1)
})
setInterval(() => { if (Object.keys(desk.progress).length) show() }, 1000)

view(() => requestAnimationFrame(() => { drawPens(); relight() }))
addEventListener('resize', () => drawPens())
document.fonts.ready.then(show)

await open()
watch()
listen()
