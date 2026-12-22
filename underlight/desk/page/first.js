import { $, fill, h } from './dom.js'
import { ask, say, sentences, spoken } from './server.js'
import { desk, show, view } from './state.js'
import { act, choose } from './actions.js'
import { size } from './tasks.js'

const LIKES = ['drawing', 'painterly', 'photograph']
const place = h('main', { id: 'first' })
$('table').before(place)

let liked = []
let proposal = null
let asking = 0

async function propose() {
  const mine = ++asking
  proposal = null
  show()
  const answer = await ask('propose_setup', { likes: liked })
  if (mine !== asking) return
  if (answer.ok) proposal = answer.result
  else desk.trouble = answer.trouble
  show()
}

function like(name) {
  liked = liked.includes(name) ? liked.filter(other => other !== name) : [...liked, name]
  liked.length ? propose() : show()
}

async function begin() {
  if (!proposal.base.ready && !await act('start_setup', { base: proposal.base.id })) return
  leave()
}

async function leave() {
  desk.firstStart = false
  await choose({ begun: true })
  $('words')?.focus()
}

view(() => {
  place.hidden = !desk.firstStart
  document.body.classList.toggle('first', desk.firstStart)
  if (place.hidden) return
  fill(place, [spoken(), liked, proposal, desk.trouble], () => [
    h('h2', {}, say('desk.title.like')),
    h('div', { class: 'likes' }, ...LIKES.map(name => h('label', {},
      h('input', { type: 'checkbox', name: 'like', value: name, checked: liked.includes(name), onchange: () => like(name) }),
      h('img', { src: `/underlight/page/likes/${name}.webp`, width: 720, height: 599, alt: '' }),
      h('span', {}, say(`desk.like.${name}`))))),
    h('div', { class: 'proposal', 'aria-live': 'polite' },
      desk.trouble ? h('p', {}, desk.trouble.say) : proposal ? offer() : liked.length ? h('p', {}, say('desk.first.reading')) : null),
    h('button', { type: 'button', class: 'later', onclick: leave }, say('desk.first.later'))
  ])
})

function offer() {
  const { base, computer, free_bytes: free } = proposal
  const toDownload = proposal.download_bytes - proposal.styles.reduce((sum, style) => sum + style.bytes_missing, 0)
  return [
    h('div', {},
      h('h3', {}, base.name),
      h('p', {}, sentences(base.what_for, base.why)),
      h('p', { class: 'terms' }, base.terms),
      h('p', { class: 'terms' }, computer)),
    h('div', { class: 'go' },
      h('button', { type: 'button', class: 'main', onclick: begin }, !base.ready && toDownload > 0 ? say('desk.first.fetch', { size: size(toDownload) }) : say('desk.first.start')),
      h('p', {}, say('desk.first.free', { free: size(free) })))
  ]
}
