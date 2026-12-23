import { $, fill, h } from './dom.js'
import { known, say, spoken, told } from './server.js'
import { desk, show, view } from './state.js'
import { repair, stop } from './actions.js'
import { openDrawer } from './drawer.js'
import { timeLeft } from './table.js'

const pace = {}, MOST_SAID = 3 * 3600

export function size(bytes) {
  const small = bytes < 1e9
  return new Intl.NumberFormat(spoken(), { style: 'unit', unit: small ? 'megabyte' : 'gigabyte', maximumFractionDigits: small ? 0 : 1 }).format(bytes / (small ? 1e6 : 1e9))
}

const name = task => (task.facts.said && say(task.facts.said.text, task.facts.said)) ?? task.facts.doing ?? task.facts.name ?? (known(`desk.task.${task.kind}`) ? say(`desk.task.${task.kind}`) : '')

/** Speed over the last half minute, because a download that was asleep is not slow. */
function secondsLeft(task) {
  const now = Date.now() / 1000
  const past = (pace[task.id] ??= [])
  if (past.at(-1)?.done !== task.done) past.push({ at: now, done: task.done })
  while (past.length > 2 && past[0].at < now - 30) past.shift()
  const [first, last] = [past[0], past.at(-1)]
  // the first seconds of a download say nothing about the rest, and nobody plans by a number of many hours
  if (last.at - first.at < 8) return 0
  const left = (task.total - task.done) * (last.at - first.at) / (last.done - first.done)
  return left < MOST_SAID ? left : 0
}

view(() => {
  const place = $('tasks')
  const shown = Object.values(desk.tasks).filter(task => task.state === 'running' || (task.state === 'failed' && !task.seen))
  place.hidden = !shown.length
  fill(place, [spoken(), shown.map(task => [task.id, task.state])], () => shown.map(task => {
    if (task.state === 'failed') {
      const trouble = told(task.trouble)
      return h('div', { class: 'task' }, h('p', {}, trouble.say), h('div', { class: 'choices' },
        ...trouble.repairs.filter(offered => desk.offers.has(offered.do)).map(offered => h('button', { type: 'button', class: 'key low', onclick: () => { task.seen = true; repair(trouble, offered, openDrawer) } }, offered.say)),
        h('button', { type: 'button', class: 'key low', onclick: () => { task.seen = true; show() } }, say('desk.close'))))
    }
    return h('div', { class: 'task', id: task.id }, h('p', { class: 'name' }), h('p', { class: 'how-far' }), h('button', { type: 'button', class: 'key low', onclick: () => stop(task.id) }, say('desk.stop')), h('div', { class: 'going', 'data-pen': 'run' }))
  }))
  for (const task of shown.filter(task => task.state === 'running')) {
    const row = document.getElementById(task.id)
    const left = 'seconds_left' in task.facts ? task.facts.seconds_left : secondsLeft(task)
    row.querySelector('.name').textContent = name(task)
    row.querySelector('.going').style.setProperty('--share', task.total ? task.done / task.total : 0)
    row.querySelector('.how-far').textContent = [task.unit === 'bytes' && task.total ? say('desk.of', { done: size(task.done), total: size(task.total) }) : '', left > 0 ? timeLeft(left) : ''].filter(Boolean).join(say('desk.comma'))
  }
})
