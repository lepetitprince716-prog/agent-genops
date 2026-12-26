import { composes, h } from '../dom.js'
import { say } from '../server.js'
import { desk, model, show } from '../state.js'
import { presets, set as turnTo, valueOf } from '../dials.js'
import { batchOf, valueNow } from '../batch/values.js'
import { icon } from '../icons.js'
import { listRow, openList } from '../knobs/list.js'
import { changeSets, keptSets } from './server_side.js'

const NEVER = ['seed', 'prompt', 'idea', 'mark', 'begins', 'picture', 'negative']
/** All that stands on the slip apart from the words and the pictures. */
const holds = () => Object.fromEntries(Object.entries(desk.touched).filter(([name, value]) => !NEVER.includes(name) && value !== ''))
/** A set for any model says only the shape; each model has its own size for it. */
const inSizes = ({ shape, ...settings }, of) => ({ ...presets(of).find(({ id }) => id === 'shape')?.stands_for[shape], ...settings })
const usual = (name, of) => name === 'styles' ? [] : batchOf()?.[name]?.tested ?? desk.card.models.find(({ id }) => id === of)?.dials?.find(({ id }) => id === name)?.tested
const alike = (one, other) => JSON.stringify(one) === JSON.stringify(other)
const nowOf = name => name === 'styles' ? (valueOf(name) ?? []) : ['count', 'variety', 'quality'].includes(name) ? valueNow(name) : valueOf(name)
const fits = one => (!one.model || one.model === model()) && Object.entries({ ...one.model && { styles: [] }, ...inSizes(one.settings, model()) }).every(([name, value]) => alike(nowOf(name) ?? '', value ?? ''))
  && Object.keys(holds()).every(name => name in one.settings || name === 'styles' || ['width', 'height'].includes(name) && 'shape' in one.settings || alike(desk.touched[name], usual(name, model())))
const isChanged = () => Boolean(desk.model) || Object.keys(holds()).length > 0
/** A set for several screens is one set, laid down in the shape that was picked. */
const inShape = (one, shape) => ({ ...one, settings: { ...one.settings, shape } })
const shapeNow = one => one.shapes?.find(({ shape }) => fits(inShape(one, shape)))?.shape
export const nowSet = () => desk.card && isChanged() && keptSets().find(one => one.shapes ? shapeNow(one) : fits(one)) || null
/** What the slip calls the set that lies there. */
export const nowCalled = () => { const one = nowSet(); return one && [one.name, one.shapes && shapeNow(one)].filter(Boolean).join(' ') }

let naming = '', gone = null, dragged = ''
export const setsKey = () => [keptSets(), nowCalled(), nowSet()?.id, isChanged(), naming, gone?.id]

/** What a set holds goes onto the slip; what is as usual there says nothing. */
function lay(one) {
  const of = one.model || model(), values = Object.entries(inSizes(one.settings, of)).filter(([name, value]) => ['width', 'height', 'styles'].includes(name) || !alike(value, usual(name, of)))
  desk.touched = one.model ? {} : Object.fromEntries(Object.entries(desk.touched).filter(([name]) => name === 'styles' || name === 'base'))
  desk.tuned = null
  turnTo(Object.fromEntries(values.filter(([name, value]) => name !== 'styles' || value.length)), of === desk.card.model ? '' : of)
}
async function keep() {
  const before = keptSets().map(({ id }) => id), told = await changeSets('keep_set', { model: model(), settings: holds() })
  await write(told && keptSets().find(({ id }) => !before.includes(id))?.id || '')
}
/** Its name can be written at once. */
async function write(id) {
  naming = id
  show()
  await null
  const field = document.querySelector('.menu-set input')
  field?.focus()
  field?.select()
}
async function forget(one) {
  const done = await changeSets('forget_set', { id: one.id })
  gone = done && { ...one, again: done.again }
  show()
}
const putBack = async () => { const { again } = gone; gone = null; await changeSets('keep_set', again) }
async function call(one, name) {
  if (naming !== one.id) return
  naming = ''
  name.trim() && name.trim() !== one.name ? await changeSets('change_set', { id: one.id, name: name.trim() }) : show()
}
const move = (id, before) => { if (id !== before) changeSets('change_set', { id, before: before || 'last' }) }
function step(event, one) {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key], all = keptSets().map(({ id }) => id), place = all.indexOf(one.id)
  if (!by) return
  event.preventDefault()
  if (!event.altKey) return document.querySelector(`.menu-set[data-id="${all[place + by]}"] button`)?.focus()
  if (all[place + by]) move(one.id, by < 0 ? all[place - 1] : all[place + 2] ?? '')
}

const named = one => h('input', { type: 'text', value: one.name, maxlength: 40, 'aria-label': say('menus.set.name'), autocomplete: 'off', spellcheck: false, onblur: event => call(one, event.target.value),
  onkeydown: event => { event.stopPropagation(); if (event.key === 'Enter' && !composes(event)) call(one, event.target.value); if (event.key === 'Escape') call(one, '') } })

const screens = (anchor, one) => openList(anchor, one.name, ({ close }) => one.shapes.map(({ shape, name }) => listRow({ name, value: shape, on: shape === shapeNow(one), act: () => { close(); lay(inShape(one, shape)) } })))

/** The one that lies there needs no words about what it holds, that stands below. Its place is for the signs then. */
function chip(one) {
  const on = nowSet()?.id === one.id, lacks = one.lacks.length > 0, signs = (on || lacks) && naming !== one.id
  const said = [naming === one.id ? named(one) : h('b', { 'data-pen': 'ring' }, one.name), !signs && h('small', {}, one.shapes ? one.shapes.map(({ shape }) => shape).join(' ') : one.holds.slice(0, 2).join(' '))]
  return h('div', { class: `menu-set ${on ? 'now' : ''} ${lacks ? 'lacks' : ''}`, 'data-id': one.id, draggable: naming !== one.id ? 'true' : null,
    ondragstart: event => { dragged = one.id; event.dataTransfer.effectAllowed = 'move'; event.dataTransfer.setData('text/plain', one.name) },
    ondragover: event => { if (dragged) event.preventDefault() },
    ondrop: event => { event.preventDefault(); const { left, width } = event.currentTarget.getBoundingClientRect(), all = keptSets().map(({ id }) => id); move(dragged, event.clientX < left + width / 2 ? one.id : all[all.indexOf(one.id) + 1] ?? ''); dragged = '' },
    ondragend: () => { dragged = '' }
  },
  naming === one.id ? h('span', { class: 'menu-lay' }, ...said) : h('button', { type: 'button', class: 'menu-lay', 'aria-pressed': String(on), title: one.holds.join('\u2002'), disabled: lacks, onclick: one.shapes ? event => screens(event.currentTarget, one) : () => lay(one), ...one.shapes && { 'aria-expanded': 'false' }, onkeydown: event => step(event, one) }, ...said),
  signs && h('span', { class: 'menu-set-signs' }, lacks && h('small', {}, say('menus.set.lacks')),
    h('button', { type: 'button', 'aria-label': say('menus.set.rename'), title: say('menus.set.rename'), onclick: () => write(one.id) }, icon('pen')),
    h('button', { type: 'button', 'aria-label': say('menus.set.away', { name: one.name }), title: say('menus.set.away', { name: one.name }), onclick: () => forget(one) }, icon('close'))))
}

/** The sets the person keeps, the one that lies there set apart. At the end is the place to keep what stands on the slip now, or to bring back what was just taken away; its room is always there, so that nothing moves when it comes. */
const atTheEnd = (sign, words, go) => h('button', { type: 'button', class: 'menu-sign menu-keep', title: words, 'aria-label': words, onclick: go }, icon(sign))
export const sets = all => h('div', { class: 'menu-sets', role: 'group', 'aria-label': say('menus.sets') }, ...all.map(chip),
  gone ? atTheEnd('undo', say('menus.set.back', { name: gone.name }), putBack) : !nowSet() && isChanged() && atTheEnd('plus', say('menus.keep'), keep))
