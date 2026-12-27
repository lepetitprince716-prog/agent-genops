import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { desk, show } from '../state.js'
import { act as send } from '../actions.js'
import { arrow, icon } from '../icons.js'
import { act, envelopes, knobs, knobsKey, missing, nameOf, nameSlip, paper } from './parts.js'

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
    desk.reading = { ...read, picture: desk.reading.picture, chosen: before.chosen ?? new Set(read.outside ?? []), instead: before.instead ?? {}, called: before.called ?? '', suggested: answer.result.title, envelope: before.envelope ?? read.envelope }
  }
  show()
}

const away = () => { desk.reading = null; desk.open = ''; show() }

export function readingSheet(place) {
  const read = desk.reading
  place.className = 'alone'
  if (!read) return void queueMicrotask(away)
  fill(place, [spoken(), 'reading', read.id, read.busy, read.failed, read.id && !read.given && knobsKey(read), read.instead, read.envelope, read.making], () => h('section', { class: 'sheet reading', 'data-lamp': '.9' }, paper(),
    h('div', { class: 'top' }, read.knobs ? goesIn(read.takes, read.gives, read.words[0], read.picture) : h('h2', {}, read.given?.name ?? say('workshop.page.reading')), !read.given && h('div', { class: 'acts' }, act('back', say('desk.never_mind'), { onclick: away }))),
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
  return [
    (read.by || read.page) && h('p', { class: 'quiet' }, say('workshop.page.by', { name: read.by || new URL(read.page).hostname })),
    read.doubtful.length > 0 && h('div', { class: 'need' }, h('p', {}, say('workshop.page.doubtful', { nodes: read.doubtful.join(', ') })), act('inside', say('workshop.page.exactly'), { href: `/?underlight_read=${read.id}`, target: '_blank' })),
    missing(read), knobs(read), envelopes(read),
    h('div', { class: 'say' }, nameSlip(read), h('button', { type: 'button', class: 'key', disabled: Boolean(read.making), onclick: () => make(read) }, say('workshop.page.make')))
  ]
}

async function make(read) {
  read.making = true
  show()
  const made = await send('make_card', { workflow: read.id, name: nameOf(read), outside: [...read.chosen].map(id => id === 'width' ? 'size' : id), envelope: read.envelope, models: read.instead })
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
    h('p', {}, lacks.length ? say('workshop.page.lacks', { what: lacks.slice(0, 6).join(say('words.between')) }) : say('workshop.page.all_here')),
    h('div', { class: 'choices' }, h('button', { type: 'button', class: 'key', onclick: async () => { const made = await send('make_card', { workflow: read.id, name: card.name }); if (made) landed(made) } }, say('workshop.page.take')), h('button', { type: 'button', class: 'key low', onclick: away }, say('workshop.page.leave')))
  ]
}
