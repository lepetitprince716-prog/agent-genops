import { $, fill, h } from './dom.js'
import { ask, say, spoken, told } from './server.js'
import { desk, show, view } from './state.js'
import { act, repair } from './actions.js'
import { size } from './tasks.js'

const drawer = $('drawer')
const ASKS = { models: 'list_models', computer: 'check_computer', ai: 'list_ai' }
const INSIDE = { models, computer, ai }

let opened = ''
let found = null

export async function openDrawer(name) {
  opened = name
  found = null
  if (!drawer.open) drawer.showModal()
  show()
  await look()
}

async function look() {
  const name = opened
  const answer = await ask(ASKS[name])
  if (name !== opened) return
  found = answer
  show()
}

drawer.addEventListener('close', () => { opened = '' })
drawer.addEventListener('click', event => { if (event.target === drawer) drawer.close() })

view(() => {
  if (!opened) return
  fill(drawer, [spoken(), opened, found, Object.values(desk.tasks).map(task => [task.id, task.state])], () => h('div', { class: 'inside' },
    h('div', { class: 'head' }, h('h2', {}, say(`desk.title.${opened}`)), h('button', { type: 'button', onclick: () => drawer.close() }, say('desk.close'))),
    !found ? h('p', {}, say(`desk.reading.${opened}`))
      : found.ok ? INSIDE[opened](found.result)
        : [h('p', {}, told(found.trouble).say)]))
})

async function doing(name, given) {
  await act(name, given)
  if (opened) await look()
}

function models({ models }) {
  return h('ul', {}, ...models.map(model => h('li', {},
    h('h3', {}, model.name),
    h('p', {}, model.terms),
    model.here
      ? h('p', { class: 'state' }, say('desk.model.here'))
      : h('button', { type: 'button', onclick: () => doing('get_ready', { model: model.id }) }, say('desk.first.fetch', { size: size(model.bytes) })))))
}

function computer({ summary, findings = [], fine }) {
  return [
    h('p', {}, summary),
    h('ul', {}, ...findings.map(finding => h('li', {}, h('p', {}, finding.say),
      ...(finding.repairs ?? []).map(offered => h('button', { type: 'button', onclick: async () => { await repair(finding, offered, openDrawer); await look() } }, offered.say))))),
    fine && h('p', {}, fine)
  ]
}

function ai({ programs = [], lines }) {
  return [
    h('ul', {}, ...programs.map(program => h('li', {},
      h('h3', {}, program.name),
      program.connected ? h('p', { class: 'state' }, say('desk.ai.connected')) : null,
      h('button', { type: 'button', onclick: () => doing(program.connected ? 'disconnect_ai' : 'connect_ai', { program: program.id }) }, say(program.connected ? 'desk.ai.disconnect' : 'desk.ai.connect'))))),
    lines && h('div', { class: 'lines' }, h('p', {}, say('desk.ai.others')), h('pre', { tabindex: '0' }, lines), h('button', { type: 'button', onclick: event => copy(lines, event.target) }, say('desk.ai.copy')))
  ]
}

async function copy(text, button) {
  await navigator.clipboard.writeText(text)
  button.textContent = say('desk.ai.copied')
}
