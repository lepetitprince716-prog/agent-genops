import { h, remember, remembered } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { sentAhead } from '../soon.js'
import { desk, show, view } from '../state.js'

import { atFeed } from '../at_feed.js'
import { inRows } from './grid.js'
import { countOf, group, tells } from './group.js'
import { asksOf, stageKey } from '../asking/asking.js'
import { asPress, isOnItsWay } from './asked.js'
import { arrives, leaves } from './flying.js'
import { findsWith, openFrom } from './opening.js'
import { isPress } from './press.js'
import { lies } from '../brothers.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('feed.css', import.meta.url).href }))

const PORTION = 16, GLANCES = [4, 8, 16], KEPT = 'underlight-glance', ROUND = 8
let glance = GLANCES.find(count => String(count) === remembered(KEPT)) ?? GLANCES[0]

/** By name, and in the order of time: the same words sort them here and on the server. */
const presses = new Map()
let order = [], below = null, loading = false, lines = null, liked = false

const run = h('div', { class: 'presses' }), end = h('div', { class: 'feed-end' })
const rolls = h('div', { class: 'rolls', tabindex: '-1', onscroll: () => { at = rolls.scrollTop } }, run, end)
const which = h('div', { class: 'which', role: 'group' }), glances = h('div', { class: 'glances', role: 'group' }), bar = h('div', { class: 'feed-bar' }, which, glances)
const element = h('section', { class: 'feed' }, bar, rolls)
/** What this page has just sent is looked at as soon as it is there. */
const SOON = 5000, STAYS = 600
let at = 0, sentAt = -SOON

const numberOf = version => Number(version.replace(/\D/g, '')) || 0
const keyOf = its => `${its.made_at} ${its.sheet} ${String(numberOf(its.version)).padStart(6, '0')}`
const nameOf = its => `${its.sheet}/${its.version}`

/** What the server tells of a version on a sheet, in the shape of the feed. */
function fromSheet(sheet, version) {
  const by_hand = Object.fromEntries(version.touched.filter(name => name in version.settings).map(name => [name, version.settings[name]]))
  return { ...version, sheet: sheet.id, version: version.id, title: sheet.title, by_hand, batch: version.batch ?? {}, liked: presses.get(`${sheet.id}/${version.id}`)?.its.liked ?? [], pieces: version.pieces.map(piece => ({ ...piece, width: piece.facts.width || version.width, height: piece.facts.height || version.height })) }
}

/** Presses, new or known. A new one goes in where its time is; the hand that looks at something below keeps it under its eyes. */
function put(all) {
  const stays = held(), came = []
  for (const its of all) {
    const name = nameOf(its), known = presses.get(name)
    if (known) { known.show(its); continue }
    const made = group(its), key = keyOf(its), place = order.findIndex(other => other.key < key)
    made.key = key
    presses.set(name, made)
    run.insertBefore(made.element, order[place]?.element ?? null)
    order.splice(place < 0 ? order.length : place, 0, made)
    came.push(made)
  }
  if (!came.length) return
  arrange(stays)
  if (came.includes(order[0]) && performance.now() - sentAt < SOON) { rolls.scrollTop = at = 0; order[0].show(undefined, undefined, true); arrives(order[0].element) }
  for (const { element } of came) nearing.observe(element)
}

function drop(name) {
  const its = presses.get(name)
  if (!its) return
  its.element.remove()
  nearing.unobserve(its.element)
  presses.delete(name)
  order = order.filter(other => other !== its)
}

const size = made => { if (lines) made.element.style.containIntrinsicBlockSize = `auto ${made.high()}px` }
const nearing = new IntersectionObserver(all => { for (const { target, isIntersecting } of all) presses.get(nameOf(target.its()))?.comes(isIntersecting) }, { root: rolls, rootMargin: '80% 0px' })

/** The next portion, as soon as the end of what lies here comes near. */
const ends = new IntersectionObserver(([{ isIntersecting }]) => { if (isIntersecting) load() }, { root: rolls, rootMargin: '150% 0px' })
async function load() {
  if (loading || below === '') return
  loading = true
  const only = liked, { ok, result } = await ask('list_drawn', { before: below ?? '', count: PORTION, liked: only }, only || below ? null : sentAhead('list_drawn'))
  loading = false
  if (!ok) return
  if (only !== liked) return load()
  below = result.below
  put(result.groups)
  first()
  show()
  // the end may still be in sight, and then nothing would call again
  ends.unobserve(end)
  ends.observe(end)
}

let lit = null
function first() {
  if (lit === order[0]) return
  lit?.show(undefined, undefined, false)
  lit = order[0] ?? null
  lit?.show(undefined, undefined, true)
}

/** The press at the upper edge and how far above it the edge is: that one stays there when all of them change their size. */
function held() {
  const edge = rolls.getBoundingClientRect().top, one = rolls.scrollTop > ROUND && order.find(({ element }) => element.getBoundingClientRect().bottom > edge + 40)
  return one ? { one, off: one.element.getBoundingClientRect().top - edge } : null
}

/** Words in the place of a picture need room, the more the smaller everything lies. */
const ROOM = { 4: 1.4, 8: 1.7, 16: 2.4 }
const ratioOf = its => Math.max((its.width || its.settings.width || 832) / (its.height || its.settings.height || 1216), tells(its) ? ROOM[glance] / countOf(its) : 0)

/** The skin says how large the paper round the pictures is. */
const measures = () => { const style = getComputedStyle(run); return Object.fromEntries(['edge', 'foot', 'inside', 'between'].map(name => [name, parseFloat(style.getPropertyValue(`--print-${name}`))])) }

function arrange(stays = held()) {
  const style = getComputedStyle(rolls), wide = rolls.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight), high = rolls.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom)
  // away from the table it has no size at all
  if (!(wide >= 1 && high >= 1) || !order.length) return
  const now = { count: glance, wide, high, ...measures(), lying: order.map(({ its }) => `${nameOf(its)} ${ratioOf(its).toFixed(3)} ${countOf(its)}`).join() }
  if (lines && Object.keys(now).every(name => now[name] === lines[name])) return
  lines = now
  const lying = inRows(order.map(({ its }) => ({ ratio: ratioOf(its), pictures: countOf(its) })), now)
  for (const [place, one] of order.entries()) { one.lie(lying[place]); size(one) }
  if (stays) rolls.scrollTop += stays.one.element.getBoundingClientRect().top - rolls.getBoundingClientRect().top - Math.min(stays.off, 0)
}
new ResizeObserver(() => arrange()).observe(rolls)
/** Where a skin lets the pictures go on under the slip, it has to know how high that is. */
new ResizeObserver(([{ target }]) => document.body.style.setProperty('--slip-high', `${target.offsetHeight}px`)).observe(document.getElementById('work'))
addEventListener('themed', () => arrange())

function look(count) {
  if (count === glance) return
  glance = count
  remember(KEPT, count)
  arrange()
  show()
}
let turned = 0
rolls.addEventListener('wheel', event => {
  if (!event.ctrlKey) return
  event.preventDefault()
  if (event.timeStamp - turned < 180) return
  turned = event.timeStamp
  look(GLANCES[Math.min(GLANCES.length - 1, Math.max(0, GLANCES.indexOf(glance) + Math.sign(event.deltaY)))])
}, { passive: false })

const taken = new WeakSet()
/** Whoever draws, here or in a chat: the sheet that is told of brings its presses along. */
function follow() {
  for (const sheet of Object.values(desk.heard)) {
    if (taken.has(sheet)) continue
    taken.add(sheet)
    const there = new Set(sheet.versions.filter(isPress).map(({ id }) => `${sheet.id}/${id}`))
    for (const name of [...presses.keys()]) if (name.startsWith(`${sheet.id}/`) && !there.has(name) && !name.endsWith(ASKED)) drop(name)
    put(sheet.versions.map(version => fromSheet(sheet, version)).filter(its => there.has(nameOf(its)) && (!liked || presses.has(nameOf(its))) && (presses.has(nameOf(its)) || below === '' || !below || keyOf(its) > below)))
  }
  first()
}

const ASKED = '/asked'
/** Words that somebody writes just now have their places in the feed already. */
let asked = ''
function followAsks() {
  const on = liked ? [] : asksOf('imagine').filter(isOnItsWay), names = new Set(on.map(ask => `${ask.sheet || ask.id}${ASKED}`)), key = JSON.stringify([stageKey('imagine'), [...names], spoken(), on.map(ask => asPress(ask).pieces.length)])
  if (key === asked) return
  asked = key
  for (const name of [...presses.keys()]) if (name.endsWith(ASKED) && !names.has(name)) drop(name)
  put(on.map(asPress))
  first()
}

/** The newest press that was drawn. */
export const newest = () => order.find(({ its }) => !its.asked)?.its ?? null
/** The same, and `null` only as long as nobody knows it. */
export const came = card => below === null ? null : order.find(({ its }) => !its.asked && its.card === card)?.its ?? {}

let said = ''
view(() => {
  if (!desk.opened) return
  follow()
  followAsks()
  if (below === null) load()
  if (!atFeed()) return
  arrange()
  for (const [name, one] of presses) if (name in desk.progress || said !== spoken()) one.show()
  if (said !== spoken() || Number(glances.dataset.now) !== glance) {
    glances.dataset.now = glance
    glances.ariaLabel = say('feed.glance')
    glances.replaceChildren(h('span', {}, say('feed.glance')), ...GLANCES.map(count => picked(String(count), count === glance, () => look(count))))
  }
  if (said !== spoken() || which.dataset.now !== String(liked)) {
    which.dataset.now = liked
    which.replaceChildren(picked(say('feed.all'), !liked, () => only(false)), picked(say('feed.liked'), liked, () => only(true)))
  }
  said = spoken()
  bar.hidden = !order.length && !liked
  document.body.classList.toggle('blank-room', !order.length && !liked && below === '')
})

const picked = (words, on, act_) => h('button', { type: 'button', class: 'feed-pick', 'data-pen': 'under', 'aria-pressed': String(on), onclick: act_ }, words)

function only(hearts) {
  if (hearts === liked) return
  liked = hearts
  for (const name of [...presses.keys()]) drop(name)
  lit = below = null
  rolls.scrollTop = at = 0
  show()
}

/** The feed as it lies on the table, at the place where it was left. */
export function feed() {
  requestAnimationFrame(() => { rolls.scrollTop = at; ends.unobserve(end); ends.observe(end) })
  return element
}
findsWith((name, number) => {
  const one = presses.get(name)
  if (!one || !element.isConnected) return null
  // the feed may have come back in this very moment
  arrange()
  rolls.scrollTop = at
  one.element.style.contentVisibility = 'visible'
  setTimeout(() => { one.element.style.contentVisibility = '' }, STAYS)
  const picture = one.pictureIn(number), its = picture?.getBoundingClientRect(), edge = rolls.getBoundingClientRect()
  return its?.width && its.bottom > edge.top && its.top < edge.bottom ? picture : null
})
/** What was just sent is looked at. */
desk.atNewest = () => rolls.scrollTop < ROUND
desk.looksUp = words => { sentAt = performance.now(); at = 0; rolls.scrollTop = 0; if (words) leaves(words) }

/** 1 to 4 open a picture of the press that is looked at. */
addEventListener('keydown', event => {
  const number = Number(event.key)
  if (!(number >= 1 && number <= 4) || event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey || !atFeed() || event.target.closest?.('input, textarea, select, dialog, .menu-glass')) return
  const edge = rolls.getBoundingClientRect().top, one = order.find(({ element }) => element.getBoundingClientRect().bottom > edge + 60)
  if (!one || one.its.asked || !(one.its.pieces.length ? lies(one.its.pieces[number - 1]) : number === 1 && one.its.picture)) return
  event.preventDefault()
  openFrom(one.its, number)
})
