import { $, fill, h } from './dom.js'
import { ask, say, spoken, told } from './server.js'
import { desk, show, view } from './state.js'
import { act } from './actions.js'
import { drawers } from './wearing.js'
import { meetAgain } from './guest.js'
import { models } from './models.js'

const drawer = $('drawer')
const ASKS = { models: 'list_models', computer: 'check_computer', ai: 'list_ai' }
const INSIDE = { models: found => models(found, model => doing('get_ready', { model })), computer, ai }

let opened = ''
let found = null
let done = ''
/** The AI program whose settings the person is being asked about. */
let asked = ''

function wonder(program) {
  asked = program
  show()
}

/** `program`: the AI program somebody pointed at already. */
export async function openDrawer(name, program = '') {
  if (name === 'packs') return drawers('pack')
  opened = name
  found = null
  asked = program
  done = ''
  desk.trouble = null
  drawer.classList.toggle('roomy', name === 'models')
  if (!drawer.open) drawer.showModal()
  show()
  await look()
}

async function look(given) {
  const name = opened
  const answer = await ask(ASKS[name], given)
  if (name !== opened) return
  found = answer
  show()
}

drawer.addEventListener('close', () => { if (opened === 'ai') meetAgain(); opened = ''; desk.trouble = null; show() })
drawer.addEventListener('click', event => { if (event.target === drawer) drawer.close() })

view(() => {
  if (!opened) return
  fill(drawer, [spoken(), opened, found, done, asked, desk.trouble, desk.busy], () => h('div', { class: 'inside' },
    h('div', { class: 'head' }, h('h2', {}, say(`desk.title.${opened}`)), h('button', { type: 'button', onclick: () => drawer.close() }, say('desk.close'))),
    !found ? h('p', { role: 'status' }, say(desk.busy ? 'desk.busy' : `desk.reading.${opened}`))
      : found.ok ? INSIDE[opened](found.result)
        : h('p', {}, told(found.trouble).say),
    desk.trouble && h('div', { class: 'wrong', role: 'alert' }, h('p', {}, told(desk.trouble).say), ...told(desk.trouble).repairs.filter(offered => desk.offers.has(offered.do)).map(offered => h('button', { type: 'button', onclick: () => doing(offered.do, offered.with) }, offered.say)))))
})

/** The exact words, for whoever wants them. */
export const exactly = ({ details }) => details && h('details', { class: 'files' }, h('summary', {}, say('desk.details')), h('span', {}, details))

async function doing(name, given) {
  if ((await act(name, given))?.asked) return drawer.close()  // the question lies on the desk
  if (opened) await look()
}

function computer({ computer, wrong, fine, report }) {
  return [
    h('p', {}, computer),
    h('ul', {}, ...wrong.map(found => h('li', {}, h('p', {}, told(found).say), exactly(told(found)),
      ...told(found).repairs.filter(offered => desk.offers.has(offered.do)).map(offered => h('button', { type: 'button', onclick: () => mend(found, offered) }, offered.say))))),
    done && h('p', {}, done),
    fine && h('p', { class: 'state' }, fine),
    report && h('div', { class: 'lines' }, h('pre', { tabindex: '0' }, report), h('button', { type: 'button', onclick: event => copy(report, event.target) }, say('desk.ai.copy')))
  ]
}

async function mend(wrong, offered) {
  if (offered.do === 'check_computer') {
    await look(offered.with)
    return drawer.querySelector('.lines')?.scrollIntoView({ block: 'end' })
  }
  const answer = await act(offered.do, offered.with)
  if (answer?.asked) return drawer.close()
  done = answer?.did ?? ''
  if (opened) await look()
}

function ai({ programs, lines }) {
  return [
    h('ul', { class: 'programs' }, ...programs.map(program => h('li', {},
      h('h3', {}, program.name),
      asked === program.id ? null
        : h('button', { type: 'button', onclick: () => program.connected ? doing('disconnect_ai', { program: program.id }) : wonder(program.id) }, say(program.connected ? 'desk.ai.disconnect' : 'desk.ai.connect')),
      asked === program.id && h('div', { class: 'asks' },
        h('p', {}, program.question.split('\n')[0]), h('pre', { tabindex: '0' }, program.writes),
        h('button', { type: 'button', onclick: () => { asked = ''; doing('connect_ai', { program: program.id }) } }, say('desk.yes')), h('button', { type: 'button', onclick: () => wonder('') }, say('desk.no'))),
      program.connected && h('p', { class: 'state' }, program.half ?? say('desk.ai.connected')),
      program.finish && h('button', { type: 'button', onclick: () => doing('connect_ai', { program: program.id }) }, say('desk.ai.finish')),
      program.then && h('p', {}, program.then)))),
    h('div', { class: 'lines' }, h('p', {}, say('desk.ai.others')), h('pre', { tabindex: '0' }, lines), h('button', { type: 'button', onclick: event => copy(lines, event.target) }, say('desk.ai.copy')))
  ]
}

async function copy(text, button) {
  await navigator.clipboard.writeText(text)
  button.textContent = say('desk.ai.copied')
}
