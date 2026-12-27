import { h } from '../dom.js'
import { icon } from '../icons.js'
import { written } from '../tool/tool.js'
import { say } from '../server.js'
import { show } from '../state.js'
import { act as send } from '../actions.js'

export const act = (sign, words, given) => h(given.href ? 'a' : 'button', { ...!given.href && { type: 'button' }, class: 'act', ...given }, icon(sign), h('span', {}, words))

export const paper = () => h('div', { class: 'paper' })

export const nameOf = of => (of.called ?? '').trim() || of.suggested || ''

/** The name is the person's, so it stands on their yellow slip. Without one it keeps the name it came with. */
export function nameSlip(of) {
  const slip = h('label', { class: `slip ${of.called ? '' : 'empty'}` }, h('textarea', {
    rows: '1', placeholder: of.suggested ? say('workshop.page.or_name', { name: of.suggested.length > 26 ? `${of.suggested.slice(0, 25)}…` : of.suggested }) : say('workshop.page.name'), 'aria-label': say('workshop.page.name'), maxlength: '60',
    oninput: event => { of.called = event.target.value.replace(/\n/g, ' '); slip.classList.toggle('empty', !of.called) },
    onkeydown: event => { if (event.key === 'Enter') event.preventDefault() }
  }))
  written(slip.firstChild).value = of.called ?? ''
  return slip
}

const MOST = 5

const short = value => String(value).split(/[\\/]/).pop().slice(0, 22)
const valueOf = knob => typeof knob.value === 'boolean' ? say(knob.value ? 'workshop.page.on' : 'workshop.page.off') : short(knob.value)
const nameOfKnob = knob => knob.id === 'width' ? say('cards.dial.size') : knob.name

/** What belongs to the whole first, then the parts as they draw: only a later one has second numbers of a kind. */
const turn = (of, part) => part ? 1 + of.knobs.filter(knob => knob.of === part && /_\d+$/.test(knob.id)).length : 0

/** The settings that stand outside, ringed. The others lie below, by the part of the workflow they belong to, once somebody wants to see them. */
export function knobs(of) {
  of.first ??= [...of.chosen]
  const opt = (knob, whose) => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(of.chosen.has(knob.id)), onclick: () => {
    of.full = !of.chosen.has(knob.id) && of.chosen.size >= MOST
    if (!of.full) of.chosen.has(knob.id) ? of.chosen.delete(knob.id) : of.chosen.add(knob.id)
    show()
  } }, `${nameOfKnob(knob)}${whose && knob.of && of.knobs.some(other => other.name === knob.name && other.of !== knob.of) ? ` (${knob.of})` : ''}`, h('span', { class: 'quiet' }, valueOf(knob)))
  const seen = of.knobs.filter(knob => of.first.includes(knob.id) || of.chosen.has(knob.id)), parts = [...new Set(of.knobs.map(knob => knob.of))].sort((one, other) => turn(of, one) - turn(of, other))
  return h('fieldset', { class: 'knobs' }, h('legend', { role: 'status', class: of.full ? 'full' : '' }, say(of.full ? 'workshop.page.full' : 'workshop.page.choose', { most: MOST })),
    ...of.every ? parts.map(part => h('div', { class: 'several' }, part && parts.length > 1 && h('b', {}, part), ...of.knobs.filter(knob => knob.of === part).map(knob => opt(knob)))) : [h('div', { class: 'several' }, ...seen.map(knob => opt(knob, true)))],
    !of.every && of.knobs.length > seen.length && act('more', say('workshop.page.every', { count: of.knobs.length }), { onclick: () => { of.every = true; show() } }))
}

export const knobsKey = of => [[...of.chosen ?? []], of.every, of.full]

const LOOK_FOR = 'https://huggingface.co/search/full-text?q='

/** What is missing, what each thing is, and every way there is to it. */
export function missing(of) {
  const models = of.models.filter(model => !model.here)
  if (!models.length && !of.packs.length) return null
  return h('div', { class: 'needs' }, h('p', { class: 'quiet' }, say('workshop.page.not_here')),
    ...of.packs.map(pack => h('div', { class: 'need' }, h('p', {}, h('b', {}, pack.name), h('span', { class: 'quiet' }, say('workshop.page.pack'))),
      pack.offer ? act('save', say('workshop.page.add'), { onclick: () => send('add_pack', { pack: pack.offer }) }) : pack.page && away(pack.page))),
    ...models.map(model => h('div', { class: 'need' },
      h('p', {}, h('b', {}, model.file), ...[model.is, model.bundle ? model.size : model.folder && say('workshop.page.put_in', { folder: `models/${model.folder}` })].filter(Boolean).map(said => h('span', { class: 'quiet' }, said))),
      model.bundle ? act('save', say('workshop.page.fetch'), { onclick: () => send('get_ready', { model: model.bundle }) }) : model.page ? away(model.page) : away(LOOK_FOR + encodeURIComponent(model.file), say('workshop.page.search')),
      !model.bundle && model.like.length > 0 && h('select', { 'aria-label': say('workshop.page.instead', { file: model.file }), onchange: event => { of.instead[model.file] = event.target.value; if (!event.target.value) delete of.instead[model.file]; show() } },
        h('option', { value: '' }, say('workshop.page.instead_short')), ...model.like.map(other => h('option', { value: other, selected: of.instead[model.file] === other }, short(other)))))))
}

const away = (page, words = new URL(page).hostname) => h('a', { href: page, target: '_blank', rel: 'noreferrer' }, words)

const ENVELOPES = ['draw', 'line', 'colour', 'change', 'move', 'solid', 'use']

export const envelopes = of => h('fieldset', { class: 'lies-in' }, h('legend', {}, say('workshop.page.envelope')), h('div', { class: 'several' }, ...ENVELOPES.map(id => h('label', { class: 'opt', 'data-pen': 'ring' },
  h('input', { type: 'radio', name: 'envelope', value: id, checked: of.envelope === id, onchange: () => { of.envelope = id; show() } }), h('span', {}, say(`desk.envelope.${id}`))))))
