import { put } from '/underlight/fonts/speaks.js'
import { $, fill, h, putWordsWith } from '../dom.js'
import { ask, hear, listen, say, speak, spoken, told, unread } from '../server.js'
import { STEPS, again, hearQuestions, refresh, reload, reply, school, act, show, start, stepOf, upwards, view } from './state.js'
import * as choose from './choose.js'
import * as look from './look.js'
import * as words from './words.js'
import * as train from './train.js'
import * as compare from './compare.js'
import * as keep from './keep.js'
import { open as see } from './who.js'

putWordsWith(put)

const SHEETS = { choose, look, words, train, compare, keep }
const asked = new URLSearchParams(location.search).get('language')

/** The sheets stay where they are; the lamp goes from one to the next. */
const sheets = Object.fromEntries(STEPS.map(step => {
  const small = h('button', { type: 'button', class: 'edge', onclick: () => { school.here = step; show() } })
  const inside = h('div', { class: 'inside' })
  const sheet = h('section', { class: 'sheet', 'data-step': step }, h('div', { class: 'pegs' }, h('i'), h('i'), h('i')), small, inside)
  $('steps').append(sheet)
  return [step, { sheet, small, inside }]
}))

view(() => {
  const { data } = school
  const others = data.others.filter(other => other.id !== data.id)
  $('rehearsal').hidden = !data.rehearsal
  $('rehearsal').textContent = data.rehearsal ?? ''
  document.title = data.name ? `${data.name} · Underlight Sketchiii` : 'Underlight Sketchiii'
  fill($('head'), [spoken(), data.id, data.name, others], () => [
    h('a', { href: '/underlight/', class: 'back' }, say('training.page.desk')),
    h('h1', { class: data.name && 'named' }, data.name ?? say('training.title.page')),
    h('div', { class: 'others' },
      others.length > 0 && h('select', { 'aria-label': say('training.page.others'), onchange: event => start(event.target.value) },
        h('option', { value: '', disabled: true, selected: true }, say('training.page.others')), ...others.map(other => h('option', { value: other.id }, `${other.name} · ${say(`training.title.${stepOf(other.stage)}`)} · ${moment(other.at)}`))),
      data.id && h('button', { type: 'button', class: 'quiet', onclick: () => start('', true) }, say('training.page.new')))
  ])
})

const moment = at => new Intl.DateTimeFormat(spoken(), { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' }).format(new Date(at))

let lastLit = school.here

view(() => {
  const { data, here } = school
  if (here !== lastLit) { lastLit = here; upwards() }
  const front = STEPS.indexOf(stepOf(data.stage))
  STEPS.forEach((step, place) => {
    const { sheet, small, inside } = sheets[step]
    const lit = step === here
    sheet.classList.toggle('lit', lit)
    sheet.classList.toggle('done', place < front || data.stage === 'kept')
    sheet.classList.toggle('coming', place > front)
    small.disabled = place > front
    small.hidden = lit
    inside.hidden = !lit
    if (lit) return void SHEETS[step].draw(inside, data)
    fill(small, [spoken(), data.id, SHEETS[step].edge(data)], () => {
      const { fact, pictures = [] } = SHEETS[step].edge(data)
      return [h('span', { class: 'name' }, say(`training.title.${step}`)), fact && h('span', { class: 'fact' }, fact), pictures.length > 0 && h('span', { class: 'peek' }, ...pictures.slice(0, 5).map(src => h('img', { src, alt: '', loading: 'lazy' })))]
    })
  })
})

view(() => {
  const trouble = school.trouble ?? school.data.trouble
  fill($('notes'), [spoken(), school.closed, trouble, school.away, school.questions.map(({ id, question }) => [id, question])], () => {
    if (school.closed) return h('div', { class: 'note' }, h('p', {}, say('training.page.closed')))
    const questions = school.questions.map(question => h('div', { class: 'note', role: 'group' }, h('p', {}, question.question), h('div', { class: 'choices' },
      h('button', { type: 'button', class: 'main', onclick: () => reply(question, true) }, say('desk.yes')),
      h('button', { type: 'button', onclick: () => reply(question, false) }, say('desk.no')))))
    if (!trouble || school.away === JSON.stringify(trouble)) return questions
    const { say: said, repairs } = told(trouble)
    return [...questions, h('div', { class: 'note', role: 'alert' }, h('p', {}, said), h('div', { class: 'choices' },
      ...repairs.map((repair, place) => h('button', { type: 'button', class: place ? '' : 'main', onclick: () => school.mend(repair) }, repair.say)),
      h('button', { type: 'button', onclick: () => { school.away = JSON.stringify(trouble); school.trouble = null; show() } }, say('desk.close'))))]
  })
})

const LEADS = { train_pictures: 'choose', train_check: 'look', train_words: 'words', train_run: 'train', train_status: 'train' }

/** Some repairs are a step of this page, the others are done on the spot. */
school.mend = async repair => {
  school.trouble = null
  school.away = JSON.stringify(school.data.trouble)
  if (repair.do === 'check_computer') return void (location.href = '/underlight/')
  if (repair.do === 'train_again') return again()
  if (repair.do in LEADS && repair.with.training && repair.with.training !== school.data.id) return start(repair.with.training)
  if (repair.do === 'train_ways') { Object.assign(school, { here: 'train', open: '' }); return void see(school.data) }
  if (repair.do in LEADS && repair.do !== 'train_run') { school.here = LEADS[repair.do]; return show() }
  await act(repair.do, repair.with)
}

hear('open', () => { if (!spoken()) return open(); if (school.closed) reload(); hearQuestions() })
hear('close', () => { school.closed = true; show() })
hear('task', refresh)
hear('request', hearQuestions)
/** The look is chosen on the desk or in a chat; the sheet from before goes once the new one is there. */
let worn = ''
hear('settings', ({ settings }) => {
  const look = JSON.stringify(settings.desk?.look ?? '')
  if (look === worn) return
  worn = look
  const before = $('theme'), next = h('link', { rel: 'stylesheet', id: 'theme', href: `/underlight/theme.css?${Date.now()}`, onload: () => before.remove() })
  before.after(next)
})
setInterval(() => { if (!document.hidden && !school.closed) refresh() }, 1500)
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh() })
addEventListener('hashchange', () => { const id = location.hash.slice(1); if (id !== (school.data.id ?? '')) start(id, !id) })

async function open() {
  const first = await ask('open_page', { language: asked ?? '' })
  const wanted = first.ok ? first.result.language : asked ?? navigator.language
  if (!await speak(wanted) && !spoken()) return unread(wanted)
  await start(location.hash.slice(1))
  document.body.classList.remove('opening')
  addEventListener('resize', show)
}

await open()
listen()
