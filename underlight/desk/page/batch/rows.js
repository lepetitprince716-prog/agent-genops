import { fill, h } from '../dom.js'
import { say, size, spoken } from '../server.js'
import { act } from '../sign.js'
import { desk, drawnFromWords, model, show, top, turnedSince } from '../state.js'
import { presets, set, valueOf, wordOf } from '../dials.js'
import { door } from '../rulers.js'
import { drawers, drawsWith, titleOf } from '../wearing.js'
import { turn } from '../live.js'
import { listRow, openList } from '../knobs/list.js'
import { slim } from '../knobs/slim.js'
import { sign } from '../knobs/pencil.js'
import { choose } from '../actions.js'
import { takes } from '../taking.js'
import { batchOf, COUNTS, countNow, isDraft, qualityNow, valueNow } from './values.js'
import { enlarge, finish, larger, onto, vary } from './going_on.js'
import { isBatch } from '../brothers.js'
import { tip } from './tip.js'
import { ratioOf } from '../feed/set.js'

const LYING = 3, CHIPS = 2

export const about = seconds => !seconds ? '' : seconds < 60 ? say('desk.about.seconds', { count: Math.max(1, Math.round(seconds)) }) : say('desk.about.minutes', { count: Math.round(seconds / 60) })

/** Label, question mark, control and value, each on its own line down the whole sheet. */
const row = (name, why, inside, value = '', given = {}) => h('div', { class: 'deal', role: 'group', 'aria-label': name, ...given }, h('span', { class: 'name' }, name, given.by && h('small', {}, given.by)), why ? tip(why, name) : h('span'), h('div', { class: 'control' }, ...[inside].flat()), typeof value === 'string' ? h('span', { class: 'value' }, value) : value)
const pick = (words, on, act_, given = {}) => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(Boolean(on)), onclick: act_, ...given }, typeof words === 'string' ? h('span', {}, words) : words)

/** Who turned it, when that was not the person. */
const by = (...names) => names.map(name => turnedSince(drawnFromWords(top()))[name]).find(its => its && !its.held && its.by !== 'person')?.by



function shapes() {
  const preset = presets().find(({ id }) => id === 'shape')
  if (!preset) return null
  const all = Object.keys(preset.stands_for), now = wordOf(preset), more = all.slice(LYING)
  const frame = option => { const { width, height } = preset.stands_for[option], long = 27 / Math.max(width, height); return h('i', { style: `width:${Math.round(width * long)}px;height:${Math.round(height * long)}px` }) }
  const turnTo = option => set({ ...preset.stands_for[option] })
  const opens = more.length > 0 && pick(more.includes(now) ? frame(now) : sign('more'), more.includes(now), () => openList(opens, preset.name, ({ close }) => more.map(option => listRow({ name: preset.options[option], value: `${preset.stands_for[option].width} × ${preset.stands_for[option].height}`, on: option === now, act() { close(); turnTo(option) } }))), { 'aria-label': say('batch.more_shapes') })
  return row(preset.name, '', [...all.slice(0, LYING).map(option => pick(frame(option), option === now, () => turnTo(option), { 'aria-label': preset.options[option], title: preset.options[option], class: 'opt frame-of' })), opens], ratioOf(valueOf('width'), valueOf('height')), { by: by('width', 'height') })
}

/** A ruler keeps its element, or the hand would lose it while it turns. */
const rulers = new Map()
function ruled(key, name, { low, high, step, tested }, turned, back) {
  const told = JSON.stringify([low, high, step, name, spoken()])
  if (rulers.get(key)?.told !== told) {
    const digits = Math.max(0, Math.round(-Math.log10(step >= 1 ? 1 : step === .05 ? .01 : step))), one = slim({ name, back: say('desk.give_back', { name }), low, high, digits, turned: value => turned(value, true), rested: value => turned(value, false), letGo: back })
    const [, line, number] = one.element.children
    rulers.set(key, { told, one, line, number })
  }
  return { ...rulers.get(key), tested }
}

function rulerRow(key, name, why, knob, now, held, turned, back, given) {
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

const styleKnob = () => door.knobs()?.knobs?.find(knob => knob.style) ?? null
const wearing = () => valueOf('styles') ?? []
const strong = value => ({ styles: wearing().map((style, place) => place ? style : { ...style, strength: value }) })

function styles() {
  const worn = wearing(), kept = (desk.favourites ?? []).filter(name => !worn.some(style => style.name === name))
  const chips = [...worn.map(({ name }) => ({ name, on: true })), ...kept.map(name => ({ name }))].slice(0, Math.max(CHIPS, worn.length))
  const wear = name => set({ styles: name ? [{ name, strength: 1 }] : [] })
  return row(say('batch.style'), '', [pick(say('batch.style.none'), !worn.length, () => wear('')), ...chips.map(({ name, on }) => pick(titleOf(name), on, () => on ? wear('') : wear(name), { title: titleOf(name), class: 'opt chip' }))],
    h('button', { type: 'button', class: 'plus', 'aria-label': say('batch.style.more'), title: say('batch.style.more'), onclick: () => drawers('style') }, sign('plus')), { by: by('styles') })
}

function models() {
  const [its] = drawsWith(), chosen = desk.card.models.find(({ id }) => id === model())
  const opens = h('button', { type: 'button', class: 'act draws', onclick: () => openList(opens, say('batch.model'), ({ close }) => [
    ...desk.card.models.map(one => listRow({ name: one.called ?? one.name, value: one.fetch ? size(one.fetch) : about(one.seconds), on: one.id === chosen?.id && !valueOf('base'), act() { close(); set({ ...valueOf('base') && { base: '' } }, one.id) } })),
    desk.offers.has('open_drawer') && listRow({ name: say('batch.model.more'), kind: 'knob-apart', act() { close(); drawers('base') } })].filter(Boolean)) },
  h('span', { class: its?.mine ? 'mine' : '' }, its?.name ?? chosen?.called ?? chosen?.name ?? ''), sign('more'))
  return row(say('batch.model'), '', opens, '', { by: its?.by })
}

/** What a picture as large as this is called. Of the usual size nobody has to hear. */
const shortSize = its => !its ? '' : Math.max(its.width, its.height) >= 3600 ? '4K' : Math.max(its.width, its.height) >= 2400 ? '3K' : ''

/** Everything a new press is made with, before the first one and after every other. */
function newRows() {
  const batch = batchOf(), quality = valueNow('quality'), made = [], draws = [models()]
  if (batch?.quality) made.push(row(batch.quality.name, '', batch.quality.tried.map(one => pick(one.name, one.id === quality, () => set({ quality: one.id }))), shortSize(qualityNow()?.size), { by: by('quality') }))
  if (batch?.count) made.push(row(batch.count.name, '', (isDraft() ? COUNTS.draft : batch.count.tried).map(count => pick(String(count), count === countNow(), () => set({ count }))), '', { by: by('count') }))
  made.push(shapes())
  if (batch?.variety && countNow() > 1 && !isDraft()) made.push(rulerRow('variety', batch.variety.name, 'variety', batch.variety, valueNow('variety'), 'variety' in desk.touched, (value, still) => turnTo('variety', value, still), () => letGo('variety')))
  if (desk.offers.has('open_drawer')) draws.push(styles())
  const knob = wearing().length === 1 && styleKnob()
  if (knob) draws.push(rulerRow('strength', say('batch.strength'), 'strength', { ...knob, tested: knob.tested ?? 1 }, wearing()[0].strength ?? 1, 'styles' in desk.touched, (value, still) => turnTo('styles', strong(value).styles, still), () => turnTo('styles', strong(knob.tested ?? 1).styles, false)))
  const more = h('div', { class: 'last' }, act('more', say('batch.more'), { class: 'draws', onclick: () => { Object.assign(desk, { turning: true, open: '' }); show(); if (desk.depth === 'first') choose({ depth: 'more' }) } }))
  return [h('div', { class: 'half' }, ...made.filter(Boolean)), h('div', { class: 'half' }, ...draws), more]
}
const turnTo = (name, value, still) => { desk.touched = { ...desk.touched, [name]: value }; desk.unsent = true; turn({ [name]: value }, { still }) }
const letGo = name => door.giveBack([name])

/** What can be made of the one picture that lies there. */
function oneRows(version, number) {
  const batch = isBatch(version) && batchOf(), made = [], count = say('batch.each', { count: valueNow('count') ?? 1 }), up = larger(), upModel = up?.models.find(({ id }) => id === up.model)
  const does = (words, go) => h('button', { type: 'button', class: 'does', onclick: go }, h('span', {}, words)), tool = (sign_, card, go = () => onto(version, number, card.id)) => act(sign_, card.name, { onclick: go })
  if (batch?.vary) made.push(row(say('batch.vary'), 'vary', [...batch.vary.tried.map(one => does(one.name, () => vary(version, number, one.id))), does(say('batch.vary.new'), () => vary(version, number, 'new'))], count))
  if (up) made.push(row(say('batch.enlarge'), 'enlarge', [does(say('batch.enlarge.plain'), () => enlarge(version, number)), batch?.quality?.tried.some(({ id }) => id === 'hd') && does(say('batch.enlarge.hd'), () => finish(version, number))].filter(Boolean), upModel?.fetch ? size(upModel.fetch) : shortSize(batch?.quality?.tried.find(({ id }) => id === 'hd')?.size)))
  const circle = desk.cards.find(({ id }) => id === desk.circle), beyond = desk.cards.find(card => takes(card, 'paper') && !card.own)
  if (circle || beyond) made.push(row(say('batch.edit'), '', [circle && tool('circle', circle), beyond && tool('beyond', beyond)].filter(Boolean)))
  const mover = desk.cards.find(card => card.envelope === 'move' && !card.own && takes(card, 'start'))
  if (mover) made.push(row(say('batch.video'), '', tool('move', mover)))
  return h('div', { class: 'half' }, ...made)
}

export const place = h('div', { class: 'dealt knob-panel' })

/** `version` and `number` name the picture that lies there large; without them the rows are for a new press. */
export function layRows(version, number) {
  const batch = batchOf(), knob = styleKnob(), turned = turnedSince(drawnFromWords(top()))
  const key = number ? ['one', version.id, number, valueNow('count')] : ['new', valueNow('quality'), countNow(), valueOf('width'), valueOf('height'), wearing().map(({ name }) => name), desk.favourites, drawsWith(), model(), 'variety' in desk.touched, 'styles' in desk.touched, knob && [knob.low, knob.high, knob.step], Object.entries(turned).map(([name, its]) => [name, its.by])]
  // under a finger nothing is laid anew
  if (![...rulers.values()].some(({ one }) => one.busy())) fill(place, [spoken(), desk.card?.id, batch, desk.cards.length, ...key], () => number ? oneRows(version, number) : newRows())
  if (number) return
  const move = (key_, value, tested, held) => {
    const its = rulers.get(key_), row = place.querySelector(`[data-ruler=${key_}]`)
    for (const name of ['yours', 'knob-held']) row?.classList.toggle(name, held)
    if (its && !its.one.busy()) its.one.set(value, tested, held)
  }
  if (batch?.variety) move('variety', valueNow('variety'), batch.variety.tested, 'variety' in desk.touched)
  if (knob && wearing().length) move('strength', wearing()[0].strength ?? 1, knob.tested ?? 1, 'styles' in desk.touched)
}
