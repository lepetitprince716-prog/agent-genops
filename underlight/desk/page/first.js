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
/** Styles the person wants along. The first picture needs none of them, so each is a yes of its own. */
let along = []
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
  if (toDownload() && !await act('start_setup', { base: proposal.base.id, styles: chosen().map(style => style.id) })) return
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
  fill(place, [spoken(), liked, proposal, along, desk.trouble], () => [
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

/** Styles that come as a file. The others are words, and the drawers have no place for those. */
const styles = () => proposal.styles.filter(style => style.bytes)

const chosen = () => styles().filter(style => along.includes(style.id))

const toDownload = () => [proposal.base, ...chosen()].reduce((sum, wanted) => sum + wanted.bytes_missing, 0)

function take(id) {
  along = along.includes(id) ? along.filter(other => other !== id) : [...along, id]
  show()
}

function offer() {
  const { base, computer, free_bytes: free } = proposal
  return [
    h('div', {},
      h('h3', {}, base.name),
      h('p', {}, sentences(base.what_for, base.why)),
      h('p', { class: 'terms' }, base.terms),
      h('p', { class: 'terms' }, computer),
      styles().length > 0 && h('fieldset', { class: 'along' }, h('legend', {}, say('desk.first.styles')),
        ...styles().map(style => h('label', {},
          h('input', { type: 'checkbox', checked: along.includes(style.id), onchange: () => take(style.id) }),
          h('span', {}, style.name),
          h('span', { class: 'terms' }, style.ready ? say('desk.model.here') : size(style.bytes_missing)),
          style.terms !== base.terms && h('span', { class: 'terms' }, style.terms))))),
    h('div', { class: 'go' },
      h('button', { type: 'button', class: 'main', onclick: begin }, toDownload() > 0 ? say('desk.first.fetch', { size: size(toDownload()) }) : say('desk.first.start')),
      h('p', {}, say('desk.first.free', { free: size(free) })))
  ]
}
