import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { desk, refused, show } from '../state.js'
import { act as send } from '../actions.js'
import { act, envelopes, knobs, knobsKey, missing, nameOf, nameSlip, paper } from './parts.js'

/** What a card of the person's own needs and holds, as it was when it was last looked at. */
const seen = {}

export async function look(card) {
  const answer = await ask('look_at_card', { card })
  if (!answer.ok) refused(answer)
  else seen[card] = answer.result
  show()
  return seen[card]
}

export const lacks = card => [...seen[card]?.packs ?? [], ...seen[card]?.models.filter(model => !model.here) ?? []].map(one => one.file ?? one.name)

function lay(card, back) {
  desk.changing = { ...card, back, was: card, chosen: new Set(card.knobs.filter(knob => knob.out).map(knob => knob.id)), instead: {}, called: card.name, suggested: card.name }
  Object.assign(desk, { open: 'changing', turning: false, connecting: false, trouble: null })
  show()
}

export async function startChanging(card) {
  const back = desk.turning, now = await look(card)
  if (now) lay(now, back)
}

function away() {
  Object.assign(desk, { open: '', turning: Boolean(desk.changing?.back), changing: null })
  show()
}

export function changingSheet(place) {
  const of = desk.changing
  place.className = 'alone'
  if (!of) return void queueMicrotask(away)
  fill(place, [spoken(), 'changing', of.card, of.changes, knobsKey(of), of.envelope, of.instead, of.making, of.models], () => h('section', { class: 'sheet changing', 'data-lamp': '.9' }, paper(),
    h('div', { class: 'top' }, h('h2', {}, say(lacks(of.card).length ? 'workshop.page.first' : 'workshop.page.change')), h('div', { class: 'acts' }, act('close', say('desk.close'), { onclick: away }))),
    missing(of), knobs(of), envelopes(of),
    h('div', { class: 'say' }, nameSlip(of), h('button', { type: 'button', class: 'key', disabled: Boolean(of.making), onclick: () => change(of) }, say('workshop.page.changed'))),
    h('div', { class: 'last' }, act('file', say('workshop.page.put_away'), { onclick: () => putAway(of) }), of.changes > 0 && act('undo', say('workshop.page.undo'), { onclick: () => undo(of) }))))
}

const ids = names => names.map(id => id === 'width' ? 'size' : id)

/** Only what is different is said, as one change, so that one touch takes it back. */
async function change(of) {
  const before = of.was.knobs.filter(knob => knob.out).map(knob => knob.id), name = nameOf(of)
  const given = {
    ...[...of.chosen].some(id => !before.includes(id)) && { outside: ids([...of.chosen].filter(id => !before.includes(id))) }, ...before.some(id => !of.chosen.has(id)) && { inside: ids(before.filter(id => !of.chosen.has(id))) },
    ...name !== of.was.name && { called: { name } }, ...of.envelope !== of.was.envelope && { envelope: of.envelope }, ...Object.keys(of.instead).length > 0 && { models: of.instead }
  }
  if (!Object.keys(given).length) return away()
  of.making = true
  show()
  const done = await send('change_card', { card: of.card, ...given })
  of.making = false
  if (done) { forget(before.filter(id => !of.chosen.has(id))); away(); look(of.card) } else show()
}

/** A setting that went inside keeps the value of the card, whatever was turned on it before. */
function forget(gone) {
  desk.touched = Object.fromEntries(Object.entries(desk.touched).filter(([name]) => !gone.includes(name)))
}

async function undo(of) {
  if (!await send('undo_change', { card: of.card })) return
  const now = await look(of.card)
  if (now && desk.changing === of) lay(now, of.back)
}

/** What lies on the table, so that a word about a card goes away with it. */
export const lies = () => `${desk.sheet?.id} ${desk.sheet?.now}`

async function putAway(of) {
  const gone = await send('put_card_away', { card: of.card })
  if (!gone) return
  desk.gone = { put_away: gone.put_away, name: gone.name, on: lies() }
  Object.assign(desk, { changing: null, open: '', hand: '', turning: false, card: desk.cards.find(card => card.id === 'text_to_picture') ?? desk.cards[0] })
  show()
}

/** The cards that were put away, at the end of the envelope they lay in. */
export const aside = envelope => {
  const lying = (desk.putAway ?? []).filter(card => card.envelope === envelope)
  return lying.length > 0 && h('div', { class: 'aside' }, h('span', {}, say('workshop.page.aside')), ...lying.map(card => act('undo', card.name, { 'aria-label': `${say('workshop.page.take_out')}: ${card.name}`, onclick: () => takeOut(card.put_away) })))
}

export async function lookAside() {
  const answer = await ask('put_away_cards') // eslint-disable-line own/heard -- the other cards stand without the ones put away
  if (answer.ok) desk.putAway = answer.result.cards
  show()
}

export async function takeOut(put_away) {
  const back = await send('take_card_out', { put_away })
  if (!back) return
  desk.gone = null
  Object.assign(desk, { open: back.envelope, fresh: back.card })
  show()
}
