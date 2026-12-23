import { fill, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, nameOf, pictureAt, show } from '../state.js'
import { act as send } from '../actions.js'
import { act, nameSlip, paper } from './parts.js'

export function startKeeping({ sheet, keep, brought }) {
  desk.keeping = { sheet, steps: keep, brought, called: '' }
  Object.assign(desk, { open: 'keeping', turning: false, connecting: false })
  show()
}

const away = () => { desk.keeping = null; desk.open = ''; show() }

const picture = id => {
  const version = desk.sheet.versions.find(version => version.id === id)
  return h('img', { src: pictureAt(nameOf(desk.sheet.id, id), version?.picture, 320), alt: '' })
}

/** The steps as the pictures they made, in the order they will come again. */
export function keepingSheet(place) {
  const kept = desk.keeping
  place.className = 'alone'
  if (!kept || kept.sheet !== desk.sheet?.id) return void queueMicrotask(away)
  fill(place, [spoken(), 'keeping', kept.sheet, kept.steps.length, kept.making], () => h('section', { class: 'sheet keeping', 'data-lamp': '.9' }, paper(),
    h('div', { class: 'top' }, h('h2', {}, say('workshop.page.keep_title')), h('div', { class: 'acts' }, act('back', say('workshop.page.away'), { onclick: away }))),
    h('ol', { class: 'strip' },
      kept.brought && h('li', {}, picture(kept.brought), h('b', {}, say('workshop.page.new_picture'))),
      ...kept.steps.map((step, place) => h('li', {}, picture(step.version), h('b', {}, step.name), h('span', { class: step.hand ? 'hand' : 'quiet' }, !place && !kept.brought ? say('workshop.page.new_words') : step.hand ? say('workshop.page.by_hand') : step.says.slice(0, 40))))),
    h('div', { class: 'say' }, nameSlip(kept), h('button', { type: 'button', class: 'key', disabled: Boolean(kept.making), onclick: () => keep(kept) }, say('workshop.page.keep')))))
}

async function keep(kept) {
  if (!kept.called.trim()) return document.querySelector('.keeping .slip textarea')?.focus()
  kept.making = true
  show()
  const made = await send('keep_steps', { sheet: kept.sheet, name: kept.called.trim() })
  kept.making = false
  if (!made) return show()
  Object.assign(desk, { keeping: null, open: made.envelope, fresh: made.card, running: { ...desk.running, keep: [] } })
  show()
}
