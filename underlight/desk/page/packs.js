import { h } from './dom.js'
import { hear, say } from './server.js'
import { desk, view } from './state.js'
import { lookAgain } from './drawers/drawers.js'
import { drawers } from './wearing.js'
import { services } from './services.js'

const BUTTON = { offered: 'add', newer: 'renew', here: 'take_back' }
const trying = new Set()

/** What the drawer of node packs shows: what waits for a restart and what is known about the person's own first, then the packs to add. */
export function packs({ packs, yours, news, after_restart, can_restart }, { act, close }) {
  const busy = Object.values(desk.tasks).some(task => task.kind === 'fit_pack' && task.state === 'running')
  const known = yours.filter(pack => pack.say)
  // The trial goes on beside the table, where every task is seen and can be stopped.
  const press = pack => pack.state === 'here' ? act('take_back_pack', { pack: pack.id }) : act('add_pack', { pack: pack.id }, close)
  return h('ul', { class: 'list' },
    h('li', {}, h('p', {}, say('packs.about')), ...news.map(one => h('p', {}, one.say))),
    after_restart && h('li', { role: 'status' },
      h('p', {}, after_restart.length ? say('packs.waits', { packs: after_restart.join(', ') }) : say('packs.waits_without')),
      can_restart && h('button', { type: 'button', onclick: () => act('restart_comfyui', {}, close) }, say('packs.restart_now'))),
    ...known.map(pack => h('li', {}, h('h3', {}, pack.folder), h('p', {}, pack.say))),
    ...packs.map(pack => h('li', {},
      h('h3', {}, pack.name),
      h('p', {}, pack.does),
      h('p', { class: 'soft' }, [pack.state === 'here' ? say(pack.runs ? 'packs.here' : 'packs.here_soon') : pack.terms, pack.state === 'yours' && say('packs.yours'), pack.state === 'withdrawn' && say('packs.withdrawn')].filter(Boolean).join(' ')),
      BUTTON[pack.state] && h('button', { type: 'button', disabled: busy, onclick: () => press(pack) }, say(`packs.button.${BUTTON[pack.state]}`, { size: say('packs.megabytes', { number: pack.megabytes }), version: pack.version })))),
    services(close))
}

/** ComfyUI came back, or the packs of this start are settled: what the open drawer says is old. */
let away = false
hear('packs', () => lookAgain('pack'))

view(() => {
  if (away && !desk.closed) lookAgain('pack')
  away = desk.closed
  for (const task of Object.values(desk.tasks)) {
    if (task.kind !== 'fit_pack') continue
    if (task.state === 'running') trying.add(task.id)
    else if (trying.delete(task.id) && task.state === 'done') drawers('pack', task.result.say)
  }
})
