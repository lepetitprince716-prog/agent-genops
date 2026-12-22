import { $, fill, h } from './dom.js'
import { ask, say, spoken } from './server.js'
import { desk, show, view } from './state.js'
import { act, choose } from './actions.js'
import { size } from './tasks.js'

const LIKES = ['drawing', 'painted', 'photograph']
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
  if (!await act('start_setup', { model: proposal.model.id, styles: proposal.styles.map(style => style.id) })) return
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
  const { model, styles, bytes, free } = proposal
  return [
    h('div', {},
      h('h3', {}, model.name),
      h('p', {}, model.why),
      styles.length > 0 && h('p', {}, say('desk.first.styles', { names: new Intl.ListFormat(spoken()).format(styles.map(style => style.name)) })),
      model.terms && h('p', { class: 'terms' }, model.terms)),
    h('div', { class: 'go' },
      h('button', { type: 'button', class: 'main', onclick: begin }, say('desk.first.fetch', { size: size(bytes) })),
      h('p', {}, say('desk.first.free', { free: size(free) })))
  ]
}
