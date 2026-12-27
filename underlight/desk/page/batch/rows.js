import { fill, h } from '../dom.js'
import { say, size, spoken } from '../server.js'
import { act } from '../sign.js'
import { desk, drawnFromWords, model, top, turnedSince } from '../state.js'
import { notTheirs, presets, said, set, valueOf, wordOf } from '../dials.js'
import { door } from '../rulers.js'
import { writings } from '../controls.js'
import { turn } from '../live.js'
import { listRow, openList } from '../knobs/list.js'
import { slim } from '../knobs/slim.js'
import { sign } from '../knobs/pencil.js'
import { takes } from '../taking.js'
import { batchOf, COUNTS, countNow, isDraft, valueNow } from './values.js'
import { again, enlarge, finish, larger, onto, vary } from './going_on.js'
import { isBatch, picturesOf } from '../brothers.js'
import { tip } from './tip.js'
import { ratioOf } from '../feed/set.js'

const LYING = 3

export const about = seconds => !seconds ? '' : seconds < 60 ? say('desk.about.seconds', { count: Math.max(1, Math.round(seconds)) }) : say('desk.about.minutes', { count: Math.round(seconds / 60) })

/** Label, question mark, control and value, each on its own line down the whole sheet. `mine` names the values the person set there: their label is yellow and gives them back. */
const row = (name, why, inside, value = '', { by = '', mine = [] } = {}) => h('div', { class: `deal ${mine.length ? 'yours' : ''}`, role: 'group', 'aria-label': name },
  mine.length ? h('button', { type: 'button', class: 'name', title: say('batch.usual', { name }), onclick: () => door.giveBack(mine) }, name) : h('span', { class: 'name' }, name, by && h('small', {}, by)),
  why ? tip(why, name) : h('span'), h('div', { class: 'control' }, ...[inside].flat()), typeof value === 'string' ? h('span', { class: 'value' }, value) : value)
const mineOf = (...names) => names.filter(name => name in desk.touched && !desk.tuned?.names.includes(name))
const pick = (inside, on, act_, given = {}) => h('button', { type: 'button', class: 'opt', 'aria-pressed': String(Boolean(on)), onclick: act_, ...given }, h('span', { 'data-pen': 'ring' }, ...[inside].flat()))
/** Words that say by themselves what they are stand in columns of one width, with no name before them. `more` opens what has no column. */
const columns = (name, options, more = null) => h('div', { class: 'deal columns', role: 'group', 'aria-label': name, style: `--columns:${options.length}` }, ...options, more)

/** Who turned it, when that was not the person. */
const by = (...names) => names.some(name => desk.tuned?.names.includes(name) && name in desk.touched) ? desk.tuned.who : names.map(name => turnedSince(drawnFromWords(top()))[name]).find(its => its && !its.held && its.by !== 'person')?.by



function shapes() {
  const preset = presets().find(({ id }) => id === 'shape')
  if (!preset) return null
  const all = Object.keys(preset.stands_for), now = wordOf(preset), first = all.slice(0, LYING), wide = valueOf('width'), high = valueOf('height'), other = Boolean(wide && high) && !first.includes(now)
  const drawn = (width, height) => { const long = 21 / Math.max(width, height); return [h('i', { style: `width:${Math.round(width * long)}px;height:${Math.round(height * long)}px` }), ratioOf(width, height)] }
  const turnTo = option => set({ ...preset.stands_for[option] })
  const opens = (other || all.length > LYING) && pick([...other ? drawn(wide, high) : [], sign('more')], other, () => openList(opens, preset.name, ({ close }) => all.slice(LYING).map(option => listRow({ name: preset.options[option], value: `${preset.stands_for[option].width} × ${preset.stands_for[option].height}`, on: option === now, act() { close(); turnTo(option) } }))), { class: 'opt opens-more', 'aria-label': say('batch.more_shapes') })
  return columns(preset.name, first.map(option => pick(drawn(preset.stands_for[option].width, preset.stands_for[option].height), option === now, () => turnTo(option), { 'aria-label': preset.options[option], title: preset.options[option] })), opens || null)
}

/** A ruler keeps its element, or the hand would lose it while it turns. */
const rulers = new Map()
function ruled(key, name, { low, high, step, tested }, turned, back) {
  const told = JSON.stringify([low, high, step, name, spoken()])
  if (rulers.get(key)?.told !== told) {
    const digits = Math.max(0, Math.round(-Math.log10(step >= 1 ? 1 : step === .05 ? .01 : step))), one = slim({ name, back: say('batch.usual', { name }), low, high, digits, turned: value => turned(value, true), rested: value => turned(value, false), letGo: back })
    const [, line, number] = one.element.children
    rulers.set(key, { told, one, line, number })
  }
  return { ...rulers.get(key), tested }
}

export function rulerRow(key, name, why, knob, now, held, turned, back, given) {
  const { one, line, number } = ruled(key, name, knob, turned, back)
  if (!one.busy()) one.set(now, knob.tested, held)
  // the class of the whole says whose it is, and the row is the whole here
  const made = row(name, why, line, number, given)
  made.classList.add('knob-slim')
  made.classList.toggle('yours', held)
  made.classList.toggle('knob-held', held)
  made.dataset.ruler = key
  return made
}

/** What a picture as large as this is called. Of the usual size nobody has to hear. */
const shortSize = its => !its ? '' : Math.max(its.width, its.height) >= 3600 ? '4K' : Math.max(its.width, its.height) >= 2400 ? '3K' : ''

const dials = () => (door.knobs()?.knobs ?? []).filter(({ id, style }) => !style && !['size', 'seed', 'model'].includes(id))

function choices(knob) {
  const now = valueOf(knob.id), rest = (knob.all ?? []).filter(one => !knob.tried.includes(one)), called = one => knob.words?.[one] ?? one
  const opens = h('button', { type: 'button', class: 'act draws', onclick: () => openList(opens, knob.name, ({ close }) => [...knob.tried, ...rest].map(one => listRow({ name: called(one), on: one === now, kind: one === rest[0] ? 'knob-apart' : '', act() { close(); set({ [knob.id]: one }) } }))) }, h('span', {}, called(now)), sign('more'))
  return row(knob.name, '', opens, '', { mine: mineOf(knob.id), by: by(knob.id) })
}

const amount = (name, words, { low, high, step }, now, turned) => h('input', { type: 'number', class: 'amount', name, 'aria-label': words, min: low, max: high, step, value: String(now ?? ''), placeholder: say('batch.any'), onchange: event => turned(event.target.value === '' ? null : Math.min(high, Math.max(low, Math.round(event.target.value / step) * step))) })
/** Exact sizes and the seed: whoever turns these knows the number. */
function numbers() {
  const all = door.knobs()?.knobs ?? [], size = all.find(({ id }) => id === 'size'), seed = all.find(({ id }) => id === 'seed')
  const side = name => amount(name, say(`cards.dial.${name}`), size[name], valueOf(name), value => value === null ? letGo(name) : set({ width: valueOf('width'), height: valueOf('height'), [name]: value }))
  return [
    size?.width && size.height && row(size.name, '', [side('width'), h('span', {}, '×'), side('height')]),
    seed && row(seed.name, '', amount('seed', seed.name, { low: 0, high: Number.MAX_SAFE_INTEGER, step: 1 }, desk.touched.seed, value => value === null ? letGo('seed') : set({ seed: value })), '', { mine: mineOf('seed') })
  ]
}

let unfolded = false
/** All that a model has besides the four everybody turns. */
export const unfold = on => unfolded = on

/** What a new press is made with, apart from its model and its styles, which have menus of their own. */
function newRows() {
  const batch = batchOf(), quality = valueNow('quality'), made = []
  if (batch?.quality) made.push(columns(batch.quality.name, batch.quality.tried.map(one => pick([one.name, shortSize(one.size) && h('small', {}, shortSize(one.size))], one.id === quality, () => set({ quality: one.id })))))
  if (batch?.count) made.push(columns(batch.count.name, (isDraft() ? COUNTS.draft : batch.count.tried).map(count => pick(count === 1 ? say('batch.single') : say('batch.lie', { count }), count === countNow(), () => set({ count })))))
  made.push(shapes())
  if (batch?.variety && countNow() > 1) made.push(dialRow('variety', batch.variety, 'variety'))
  if (unfolded) made.push(...dials().map(knob => knob.kind === 'number' ? dialRow(knob.id, knob) : knob.kind === 'choice' ? choices(knob) : null), ...numbers(), ...writings())
  return h('div', { class: 'deals' }, ...made.filter(Boolean))
}
const nowOf = id => id === 'variety' ? valueNow(id) : valueOf(id)
const dialRow = (id, knob, why = '') => rulerRow(id, knob.name, why, knob, nowOf(id), mineOf(id).length > 0, (value, still) => turnTo(id, value, still), () => letGo(id), { by: by(id), mine: mineOf(id) })
const turnTo = (name, value, still) => { notTheirs([name]); desk.touched = { ...desk.touched, [name]: value }; desk.unsent = true; turn({ [name]: value }, { still }) }
const letGo = name => door.giveBack([name])

/** What can be made of the one picture that lies there. */
function oneRows(version, number) {
  if (picturesOf(version)[number - 1]?.away) return h('div', { class: 'deals' })
  const batch = isBatch(version) && batchOf(), made = [], count = say('batch.each', { count: valueNow('count') ?? 1 }), up = larger(), upModel = up?.models.find(({ id }) => id === up.model)
  const does = (words, go) => h('button', { type: 'button', class: 'does', onclick: go }, h('span', {}, words)), tool = (sign_, card, go = () => onto(version, number, card.id)) => act(sign_, card.name, { onclick: go })
  if (batch?.vary) made.push(row(say('batch.vary'), 'vary', [...batch.vary.tried.map(one => does(one.name, () => vary(version, number, one.id))), does(say('batch.vary.new'), () => vary(version, number, 'new'))], count))
  else if (desk.cards.some(({ id }) => id === version.card) && again(version)) made.push(row(say('batch.vary'), '', does(say('feed.again.one'), again(version))))
  if (up) made.push(row(say('batch.enlarge'), 'enlarge', [does(say('batch.enlarge.plain'), () => enlarge(version, number)), batch?.quality?.tried.some(({ id }) => id === 'hd') && does(say('batch.enlarge.hd'), () => finish(version, number))].filter(Boolean), upModel?.fetch ? size(upModel.fetch) : shortSize(batch?.quality?.tried.find(({ id }) => id === 'hd')?.size)))
  const circle = desk.cards.find(({ id }) => id === desk.circle), beyond = desk.cards.find(card => takes(card, 'paper') && !card.own)
  if (circle || beyond) made.push(row(say('batch.edit'), '', [circle && tool('circle', circle), beyond && tool('beyond', beyond)].filter(Boolean)))
  const mover = desk.cards.find(card => card.envelope === 'move' && !card.own && takes(card, 'start'))
  if (mover) made.push(row(say('batch.video'), '', tool('move', mover)))
  return h('div', { class: 'deals' }, ...made)
}

export const place = h('div', { class: 'dealt knob-panel' })

/** Under a finger nothing is laid anew. */
export const anyBusy = () => [...rulers.values()].some(({ one }) => one.busy())
export function moveRuler(root, key, value, tested, held) {
  const its = rulers.get(key), row = root.querySelector(`[data-ruler="${CSS.escape(key)}"]`)
  for (const name of ['yours', 'knob-held']) row?.classList.toggle(name, held)
  if (its && !its.one.busy()) its.one.set(value, tested, held)
}

/** `version` and `number` name the picture that lies there large; without them the rows are for a new press. */
export function layRows(version, number) {
  const batch = batchOf(), turned = turnedSince(drawnFromWords(top())), dealt = unfolded ? dials() : []
  const key = number ? ['one', version.id, number, valueNow('count'), picturesOf(version)[number - 1]?.away] : ['new', valueNow('quality'), countNow(), valueOf('width'), valueOf('height'), model(), Object.keys(desk.touched), desk.tuned?.names, unfolded, dealt, dealt.filter(({ kind }) => kind !== 'number').map(({ id }) => valueOf(id)), desk.touched.seed, said().length, Object.entries(turned).map(([name, its]) => [name, its.by])]
  if (!anyBusy()) fill(place, [spoken(), desk.card?.id, batch, desk.cards.length, ...key], () => number ? oneRows(version, number) : newRows())
  if (number) return
  if (batch?.variety) moveRuler(place, 'variety', valueNow('variety'), batch.variety.tested, mineOf('variety').length > 0)
  for (const knob of dealt) if (knob.kind === 'number') moveRuler(place, knob.id, valueOf(knob.id), knob.tested, mineOf(knob.id).length > 0)
}
