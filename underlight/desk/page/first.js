import { $, fill, h } from './dom.js'
import { ask, say, sentences, size, spoken, told } from './server.js'
import { desk, show, view } from './state.js'
import { act, choose, repair } from './actions.js'
import { openDrawer } from './drawer.js'

const LIKES = ['drawing', 'painterly', 'photograph']
const place = h('main', { id: 'first', class: 'sheet', 'data-lamp': '1' })
$('table').before(place)

let liked = []
let proposal = null
/** The language the proposal is written in. In another one it is asked for again. */
let wordedIn = ''
/** Styles the person wants along. The first picture needs none of them, so each is a yes of its own. */
let along = []
let asking = 0
let starting = false

async function propose() {
  const mine = ++asking
  proposal = desk.trouble = null
  wordedIn = spoken()
  show()
  if (!liked.length) return
  const answer = await ask('propose_setup', { likes: liked })
  if (mine !== asking) return
  if (answer.ok) proposal = answer.result
  else if (answer.closed) desk.closed = true
  else desk.trouble = answer.trouble
  show()
}

function like(name) {
  liked = liked.includes(name) ? liked.filter(other => other !== name) : [...liked, name]
  propose()
}

async function begin() {
  if (starting) return
  starting = true
  show()
  const begun = await act('start_setup', { base: proposal.base.id, styles: chosen().map(style => style.id) })
  starting = false
  begun ? leave() : show()
}

async function leave() {
  desk.firstStart = false
  desk.trouble = null
  await choose({ begun: true })
  $('words')?.focus()
}

/** What an AI asks comes first: over its question nobody could say yes. After a no the first page is there again. */
let aside = false
view(() => {
  if (desk.firstStart && desk.questions.length) Object.assign(desk, { firstStart: false }), aside = true, show()
  else if (aside && !desk.questions.length && ['yes', 'no'].includes(desk.answered)) {
    aside = false
    if (desk.answered === 'no') desk.firstStart = true, show()
  }
})

view(() => {
  place.hidden = !desk.firstStart
  document.body.classList.toggle('first', desk.firstStart)
  if (place.hidden) return
  if (liked.length && wordedIn !== spoken()) return void propose()
  const wrong = desk.trouble && told(desk.trouble)
  fill(place, [spoken(), liked, proposal, along, starting, wrong], () => [
    h('div', { class: 'paper' }),
    h('h2', {}, say('desk.title.like')),
    h('div', { class: 'likes' }, ...LIKES.map(name => h('label', {},
      h('input', { type: 'checkbox', name: 'like', value: name, checked: liked.includes(name), onchange: () => like(name) }),
      h('img', { src: `/underlight/page/likes/${name}.webp`, width: 720, height: 599, alt: '' }),
      h('span', {}, say(`desk.like.${name}`))))),
    h('div', { class: 'proposal', 'aria-live': 'polite' },
      wrong ? stuck(wrong) : proposal ? (proposal.base.runs ? offer() : cannot()) : liked.length ? h('p', {}, say('desk.first.reading')) : null),
    (!proposal || wrong || proposal.base.runs) && h('button', { type: 'button', class: 'later', onclick: leave }, say('desk.first.later'))
  ])
})

const styles = () => proposal.styles.filter(style => style.bytes)

const chosen = () => styles().filter(style => along.includes(style.id))

const sum = what => [proposal.base, ...chosen()].reduce((all, wanted) => all + wanted[what], 0)

function take(id) {
  along = along.includes(id) ? along.filter(other => other !== id) : [...along, id]
  show()
}

/** A model that does not read the person's language is still right for them when their AI writes. They hear it before the download. */
function readsOnlyEnglish(id) {
  const model = desk.cards.flatMap(card => card.models).find(model => model.loads === id)
  return Boolean(model?.reads.length) && !model.reads.includes(spoken())
}

function offer() {
  const { base, computer } = proposal
  return [
    h('div', { class: 'base' },
      h('h3', {}, base.name),
      h('p', {}, sentences(base.what_for, base.why)),
      readsOnlyEnglish(base.id) && h('p', {}, say('desk.first.english')),
      h('p', { class: 'terms' }, base.terms),
      h('p', { class: 'terms' }, sentences(computer, base.fits))),
    styles().length > 0 && h('fieldset', { class: 'along' }, h('legend', {}, say('desk.first.styles')),
      ...styles().map(style => h('label', {},
        h('input', { type: 'checkbox', name: 'style', value: style.id, checked: along.includes(style.id), onchange: () => take(style.id) }),
        h('span', {}, style.name),
        h('span', { class: 'terms' }, style.bytes_to_download ? size(style.bytes_to_download) : say('desk.model.here')),
        h('span', { class: 'terms why' }, sentences(style.why, style.terms !== base.terms && style.terms))))),
    h('div', { class: 'go' }, ...go())
  ]
}

function go() {
  const { base, folder, free_bytes: free, spare_bytes: spare } = proposal
  const needed = sum('bytes_to_write')
  if (needed && free < needed + spare) {
    return [
      h('p', { role: 'alert' }, say('trouble.model_needs_room', { name: base.name, needed: size(needed + spare), free: size(free), folder })),
      h('button', { type: 'button', class: 'key', onclick: propose }, say('trouble.model_needs_room.get_ready'))
    ]
  }
  const download = sum('bytes_to_download')
  return [
    h('button', { type: 'button', class: 'key', disabled: starting, onclick: begin }, download ? say('desk.first.fetch', { size: size(download) }) : say('desk.first.start')),
    needed > 0 && h('p', {}, say('desk.first.free', { free: size(free) }))
  ]
}

/** Nothing here can draw on this computer, so nothing is offered for download. */
function cannot() {
  const { base, computer } = proposal
  return [
    h('div', { class: 'base' }, h('h3', {}, say('desk.first.cannot')), h('p', {}, sentences(say('desk.first.smallest'), base.fits)), h('p', { class: 'terms' }, computer)),
    h('div', { class: 'go' }, h('button', { type: 'button', class: 'key', onclick: leave }, say('desk.first.later')))
  ]
}

/** `get_ready` would bring one model alone; here it means the same proposal once more. */
function stuck(wrong) {
  const repairs = wrong.repairs.filter(offered => offered.do !== 'get_ready' && desk.offers.has(offered.do))
  return [
    h('p', { class: 'base', role: 'alert' }, wrong.say),
    h('div', { class: 'go' },
      h('button', { type: 'button', class: 'key', onclick: propose }, say('desk.first.look_again')),
      ...repairs.map(offered => h('button', { type: 'button', onclick: () => repair(wrong, offered, openDrawer) }, offered.say)))
  ]
}
