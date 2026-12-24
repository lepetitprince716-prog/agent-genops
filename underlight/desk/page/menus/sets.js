import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, model, show } from '../state.js'
import { set as turnTo } from '../dials.js'
import { icon } from '../icons.js'
import { changeSets, keptSets } from './server_side.js'

const NEVER = ['seed', 'prompt', 'idea', 'mark', 'begins', 'picture']
/** All that stands on the slip apart from the words and the pictures. */
const holds = () => Object.fromEntries(Object.entries(desk.touched).filter(([name, value]) => !NEVER.includes(name) && value !== ''))
const alike = settings => JSON.stringify(Object.entries(settings).sort(([one], [other]) => one < other ? -1 : 1))
export const nowSet = () => desk.card && keptSets().find(one => (one.model || desk.card.model) === model() && alike(one.settings) === alike(holds())) || null

let naming = '', gone = null, dragged = ''
export const setsKey = () => [keptSets(), nowSet()?.id, naming, gone?.id]

function lay(one) {
  desk.touched = {}
  turnTo({ ...one.settings }, !one.model || one.model === desk.card.model ? '' : one.model)
}
async function keep() {
  const before = keptSets().map(({ id }) => id), told = await changeSets('keep_set', { model: model(), settings: holds() })
  naming = told ? keptSets().find(({ id }) => !before.includes(id))?.id ?? '' : ''
  show()
  document.querySelector('.menu-set input')?.select()
}
async function forget(one) {
  await changeSets('forget_set', { id: one.id })
  gone = one
  show()
}
const putBack = async () => { const { name, model, settings } = gone; gone = null; await changeSets('keep_set', { name, model, settings }) }
async function call(one, name) {
  if (naming !== one.id) return
  naming = ''
  name.trim() && name.trim() !== one.name ? await changeSets('change_set', { id: one.id, name: name.trim() }) : show()
}
/** `before` nobody is the end: all that follow go before this one. */
async function move(id, before) {
  const all = keptSets().map(one => one.id), place = all.indexOf(id)
  if (id === before || all[place + 1] === before) return
  if (before) return changeSets('change_set', { id, before })
  for (const other of all.slice(place + 1)) await changeSets('change_set', { id: other, before: id })
}
function step(event, one) {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key], all = keptSets().map(({ id }) => id), place = all.indexOf(one.id)
  if (!by) return
  event.preventDefault()
  if (!event.altKey) return document.querySelector(`.menu-set[data-id="${all[place + by]}"] button`)?.focus()
  if (all[place + by]) move(one.id, by < 0 ? all[place - 1] : all[place + 2] ?? '')
}

const named = one => h('input', { type: 'text', value: one.name, maxlength: 40, 'aria-label': say('menus.set.name'), autocomplete: 'off', spellcheck: false, onblur: event => call(one, event.target.value),
  onkeydown: event => { event.stopPropagation(); if (event.key === 'Enter' && !event.isComposing) call(one, event.target.value); if (event.key === 'Escape') call(one, '') } })

function chip(one) {
  const on = nowSet()?.id === one.id, small = one.lacks.length ? say('menus.set.lacks') : one.holds.slice(0, 2).join('\u2002')
  const said = [naming === one.id ? named(one) : h('b', {}, one.name), h('small', {}, small)]
  return h('div', { class: `menu-set ${on ? 'now' : ''} ${one.lacks.length ? 'lacks' : ''}`, 'data-id': one.id, draggable: naming !== one.id ? 'true' : null,
    ondragstart: event => { dragged = one.id; event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('text/plain', one.name) },
    ondragover: event => { if (dragged) event.preventDefault() },
    ondrop: event => { event.preventDefault(); const { left, width } = event.currentTarget.getBoundingClientRect(), all = keptSets().map(({ id }) => id); move(dragged, event.clientX < left + width / 2 ? one.id : all[all.indexOf(one.id) + 1] ?? ''); dragged = '' },
    ondragend: () => { dragged = '' }
  },
  naming === one.id ? h('span', { class: 'menu-lay' }, ...said) : h('button', { type: 'button', class: 'menu-lay', 'aria-pressed': String(on), title: one.holds.join('\u2002'), disabled: one.lacks.length > 0, onclick: () => lay(one), onkeydown: event => step(event, one) }, ...said),
  (on || one.lacks.length > 0) && naming !== one.id && h('span', { class: 'menu-set-signs' },
    h('button', { type: 'button', 'aria-label': say('menus.set.rename'), title: say('menus.set.rename'), onclick: () => { naming = one.id; show(); document.querySelector('.menu-set input')?.select() } }, icon('pen')),
    h('button', { type: 'button', 'aria-label': say('menus.set.away', { name: one.name }), title: say('menus.set.away', { name: one.name }), onclick: () => forget(one) }, icon('close'))))
}

/** The sets the person keeps, the one that lies there set apart, and a place to keep what stands on the slip now. */
export const sets = all => h('div', { class: 'menu-sets', role: 'group', 'aria-label': say('menus.sets') }, ...all.map(chip),
  gone ? h('button', { type: 'button', class: 'menu-keep', onclick: putBack }, icon('undo'), h('span', {}, say('menus.set.back', { name: gone.name }))) : null,
  !nowSet() && Object.keys(holds()).length + Number(Boolean(desk.model)) > 0 && h('button', { type: 'button', class: 'menu-keep', onclick: keep }, icon('plus'), h('span', {}, say('menus.keep'))))
