import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { desk, show } from '../state.js'
import { act as send } from '../actions.js'
import { arrow, icon } from '../icons.js'
import { act, nameSlip, paper } from './parts.js'

const MOST = 5, FIRST = 12

/** What was read stays until a card is made of it or it is put away. */
export async function startReading(given) {
  const before = desk.reading?.id && given.workflow === desk.reading.id ? desk.reading : {}
  desk.reading = { ...before, busy: true, picture: given.picture ?? before.picture }
  Object.assign(desk, { open: 'reading', turning: false, connecting: false, trouble: null })
  show()
  const answer = given.document ? await ask('open_workflow', { document: given.document, title: given.title ?? '' }) : await ask('read_workflow', given.file ? { file: given.file } : { workflow: given.workflow })
  if (!answer.ok) desk.reading = { failed: answer.trouble?.say ?? say('desk.closed') }
  else {
    const read = answer.result.card ? { given: answer.result.card, id: answer.result.workflow } : answer.result
    desk.reading = { ...read, picture: desk.reading.picture, chosen: before.chosen ?? new Set(read.outside ?? []), instead: before.instead ?? {}, called: before.called ?? "", envelope: before.envelope ?? read.envelope }
  }
  show()
}

const away = () => { desk.reading = null; desk.open = ''; show() }

export function readingSheet(place) {
  const read = desk.reading
  place.className = 'alone'
  if (!read) return void queueMicrotask(away)
  fill(place, [spoken(), 'reading', read.id, read.busy, read.failed, [...read.chosen ?? []], read.instead, read.envelope, read.every, read.making], () => h('section', { class: 'sheet reading', 'data-lamp': '.9' }, paper(),
    h('div', { class: 'top' }, h('h2', {}, read.given?.name ?? read.title ?? say('workshop.page.reading')), h('div', { class: 'acts' }, act('back', say('workshop.page.away'), { onclick: away }))),
    ...read.failed ? [h('p', { role: 'alert' }, read.failed)] : read.busy ? [h('p', { class: 'quiet', role: 'status' }, say('workshop.page.busy'))] : read.given ? cardOfOthers(read) : workflow(read)))
}

const SIGNS = { words: 'pen', picture: 'image', clip: 'play', sound: 'move', model: 'inside', other: 'file' }

function goesIn(kinds, gives, words, picture) {
  const each = [...new Set(kinds)].map(kind => ({ kind, count: kinds.filter(one => one === kind).length }))
  return h('div', { class: 'in-and-out' },
    ...each.map(({ kind, count }) => h('span', { class: 'thing' }, icon(SIGNS[kind] ?? 'file'), kind === 'words' && words ? h('em', {}, words) : `${say(`workshop.page.${kind}`)}${count > 1 ? ` × ${count}` : ''}`)),
    arrow(), h('span', { class: 'thing out' }, picture ? h('img', { src: picture, alt: say(`workshop.page.${gives}`) }) : [icon(SIGNS[gives] ?? 'file'), say(`workshop.page.${gives}`)]))
}

function workflow(read) {
  const missing = read.models.filter(model => !model.here)
  return [
    goesIn(read.takes, read.gives, read.words[0], read.picture),
    (read.by || read.page) && h('p', { class: 'quiet' }, say('workshop.page.by', { name: read.by || new URL(read.page).hostname })),
    needs(read, missing),
    h('fieldset', { class: 'knobs' }, h('legend', {}, say('workshop.page.choose', { most: MOST })),
      h('div', { class: 'several' }, ...read.knobs.filter((knob, place) => read.every || place < FIRST || read.chosen.has(knob.id)).map(knob => h('button', {
        type: 'button', class: 'opt', 'aria-pressed': String(read.chosen.has(knob.id)), disabled: !read.chosen.has(knob.id) && read.chosen.size >= MOST,
        onclick: () => { read.chosen.has(knob.id) ? read.chosen.delete(knob.id) : read.chosen.add(knob.id); show() }
      }, h('span', { class: 'pen-room', 'data-pen': 'ring' }), knob.id === 'width' ? say('cards.dial.size') : knob.name, h('span', { class: 'quiet' }, valueOf(knob)))),
      !read.every && read.knobs.length > FIRST && h('button', { type: 'button', class: 'key low', onclick: () => { read.every = true; show() } }, say('workshop.page.every', { count: read.knobs.length })))),
    envelopes(read),
    h('div', { class: 'say' }, nameSlip(read), h('button', { type: 'button', class: 'key', disabled: Boolean(read.making), onclick: () => make(read) }, say('workshop.page.make')))
  ]
}

const short = value => String(value).split(/[\\/]/).pop().slice(0, 22)
const valueOf = knob => typeof knob.value === 'boolean' ? say(knob.value ? 'workshop.page.on' : 'workshop.page.off') : short(knob.value)

function needs(read, missing) {
  const exact = read.doubtful.length > 0 && h('div', { class: 'need' }, h('p', {}, say('workshop.page.doubtful', { nodes: read.doubtful.join(', ') })), h('a', { class: 'act', href: `/?underlight_read=${read.id}`, target: '_blank' }, icon('inside'), h('span', {}, say('workshop.page.exactly'))))
  const packs = read.packs.map(pack => h('div', { class: 'need' }, h('p', {}, h('b', {}, pack.name), h('span', { class: 'quiet' }, say('workshop.page.pack'))),
    pack.offer ? h('button', { type: 'button', class: 'key', onclick: () => send('add_pack', { pack: pack.offer }) }, say('workshop.page.add')) : pack.page && h('a', { href: pack.page, target: '_blank', rel: 'noreferrer' }, new URL(pack.page).hostname)))
  if (!missing.length && !read.packs.length) return [exact, h('p', { class: 'quiet' }, say('workshop.page.all_here'))]
  return h('div', { class: 'needs' }, exact, ...packs, ...missing.map(model => h('div', { class: 'need' },
    h('p', {}, h('b', {}, model.file), h('span', { class: 'quiet' }, model.size || say('workshop.page.not_here'))),
    model.bundle ? h('button', { type: 'button', class: 'key', onclick: () => send('get_ready', { model: model.bundle }) }, icon('save'), say('workshop.page.fetch'))
      : model.like.length > 0 ? h('select', { 'aria-label': say('workshop.page.instead', { file: model.file }), onchange: event => { read.instead[model.file] = event.target.value; if (!event.target.value) delete read.instead[model.file]; show() } },
        h('option', { value: '' }, say('workshop.page.instead_short')), ...model.like.map(other => h('option', { value: other, selected: read.instead[model.file] === other }, short(other))))
        : model.page && h('a', { href: model.page, target: '_blank', rel: 'noreferrer' }, new URL(model.page).hostname))))
}

const ENVELOPES = ['draw', 'line', 'colour', 'change', 'move', 'solid', 'use']

export const envelopes = read => h('fieldset', { class: 'lies-in' }, h('legend', {}, say('workshop.page.envelope')), h('div', { class: 'several' }, ...ENVELOPES.map(id => h('label', { class: 'opt' },
  h('span', { class: 'pen-room', 'data-pen': 'ring' }), h('input', { type: 'radio', name: 'envelope', value: id, checked: read.envelope === id, onchange: () => { read.envelope = id; show() } }), say(`desk.envelope.${id}`)))))

async function make(read) {
  if (!read.called?.trim()) return document.querySelector('.reading .slip textarea')?.focus()
  read.making = true
  show()
  const made = await send('make_card', { workflow: read.id, name: read.called.trim(), outside: [...read.chosen].map(id => id === 'width' ? 'size' : id), envelope: read.envelope, models: read.instead })
  read.making = false
  if (made) landed(made)
  else show()
}

function landed(made) {
  desk.reading = null
  desk.open = made.envelope
  desk.fresh = made.card
  show()
}

/** Somebody gave it away: who, what it needs, and nothing before the person says yes. */
function cardOfOthers(read) {
  const card = read.given, lacks = [...card.models.filter(model => !model.here).map(model => `${model.file} ${model.size}`.trim()), ...card.missing_nodes, ...card.missing_cards]
  return [
    card.promise && h('p', {}, card.promise),
    h('p', { class: 'quiet' }, say('workshop.page.by', { name: card.by || say('workshop.page.nobody') }), card.terms && ` ${card.terms}`),
    h('p', {}, lacks.length ? say('workshop.page.lacks', { what: lacks.slice(0, 6).join(', ') }) : say('workshop.page.all_here')),
    h('div', { class: 'choices' }, h('button', { type: 'button', class: 'key', onclick: async () => { const made = await send('make_card', { workflow: read.id, name: card.name }); if (made) landed(made) } }, say('workshop.page.take')), h('button', { type: 'button', class: 'key low', onclick: away }, say('workshop.page.leave')))
  ]
}
