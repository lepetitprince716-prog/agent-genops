import { $, fill, h } from './dom.js'
import { known, say, sentences, spoken, told } from './server.js'
import { desk, drawnFromWords, filmOf, isBroken, isGoing, isLettered, isWall, leftToSay, nameOf, onlyWords, pictureAt, pictureUnder, show, top, view } from './state.js'
import { askForLight, changePlace, dismiss, keepLight, lampsInAnswer, progressOf, putOnTop, redraw, repair, reply, shine, takeLamp, waysToChange } from './actions.js'
import { exactly, openDrawer } from './drawer.js'
import { valueOf } from './dials.js'
import { isStrip, strip } from './rulers.js'
import { slip } from './slip/slip.js'
import { lamp } from './lamp/lamp.js'
import { lettersOver } from './lettering/mount.js'
import { coloursOver } from './colours/hook.js'
import { choosePicture } from './colours/drop.js'
import { savingOver } from './saving/mount.js'
import { setUp, staged, stageOf } from './stage/mount.js'
import { solidOf, solidOn } from './turntable/mount.js'
import { isOver, over, told as saidOf } from './moved/moved.js'
import { isStill, still } from './cast/cast.js'
import { partsOver, withoutWords } from './finish/parts.js'
import { grown, isLarger, largerOver, magnified } from './finish/larger.js'
import { beyondOver, grownOver, grownRatio, grownTold, growing, isGrown } from './beyond/beyond.js'
import { gradeOver } from './grade/grade.js'
import { liftingOver } from './apart/lifting.js'
import { isApart, layersOver, layersTold } from './apart/lying.js'
import { act } from './sign.js'
import { giveAct } from './given.js'
import { isYours, outside } from './outside.js'
import { askedBy, doubts as open, question, questionKey } from './guest.js'
import { isDown } from './live.js'
import { wallOf } from './wall/wall.js'
import { modeOf } from './wall/place.js'
import { hasWeight, stays, weighing } from './strokes/over.js'
import { film, keepFrame } from './clip/film.js'
import { movesOver } from './clip/moves.js'
import { rowOver } from './clip/row.js'
import { keepOver } from './clip/keep.js'
import { isUnread } from './english.js'
import { begun } from './begun.js'
import { cardOf, hold, liesBeside, nameOfTool, save, take, takes } from './taking.js'
import { inHand, toolOn } from './hand.js'
import { isLow, isPane } from './low.js'
import { staysOver } from './between.js'
import { one } from './batch/one.js'
import { openedIn } from './brothers.js'
import { laysOut } from './batch/layout.js'
import { feed } from './feed/feed.js'
import { atFeed } from './at_feed.js'
import { toFeed } from './feed/opening.js'
import { mends } from './asking/shows.js'
import { stageKey } from './asking/asking.js'

const WIDE = 1216 / 832
const measured = {}
const gone = new Set()
const isGone = (version, name) => gone.has(name + version?.picture)
addEventListener('resize', show)
const drawing = isGoing

/** On a narrow page the button that drew this lies far below it. What has just come is looked at from its top. */
let lookedAt = ''
function fromTheTop(name) {
  if (name && name !== lookedAt && !desk.next.trim() && table.getBoundingClientRect().top < 0) scrollTo({ top: 0 })
  lookedAt = name
}

const table = $('table'), stage = $('stage'), root = document.documentElement
const KIND = { slipOn: 'slipped', lampOn: 'lamped', lettersOn: 'spread', coloursOn: 'coloured', savingOn: 'spread', staged: 'spread', five: 'spread five' }

/** The sheet that lies there and its shape. A person's own picture lies there before it has a sheet. */
let lay = {}

/** What is written under a picture takes as many lines as it needs, and the picture leaves it that much. */
const written = new ResizeObserver(all => root.style.setProperty('--told', `${all.at(-1).target.offsetHeight}px`))
let line = null
function leaveRoom() {
  const now = stage.querySelector('.what-moved')
  if (now === line) return
  if (line) written.unobserve(line)
  line = now
  if (now) written.observe(now)
}

view(() => {
  showNotes()
  table.hidden = desk.firstStart
  if (table.hidden) return
  const version = top(), coming = desk.bringing, name = version ? nameOf(desk.sheet.id, version.id) : '', tool = staged() ? 'staged' : version?.state === 'done' && toolOn() || (version && !coming && isStrip(version) ? 'five' : '')
  fromTheTop(name)
  const batch = laysOut(), feeding = atFeed()
  const wall = !tool && !coming && isWall(version), picking = wall && modeOf(version)
  const bare = tool === 'partsOn' ? withoutWords(version) : version
  const ratio = wall ? WIDE : bare !== version ? bare.width / bare.height : coming?.ratio ?? measured[name + version?.picture] ?? (isGrown(version) && !version.width ? grownRatio(version) : version?.width ? version.width / version.height : shapeBelow(version) || (outside()?.ratio?.() || (desk.card && valueOf('width') / valueOf('height')) || WIDE))
  root.style.setProperty('--ratio', ratio)
  const body = document.body.classList
  body.toggle('batch', batch)
  body.toggle('feeding', feeding)
  body.toggle('rest', !version && !tool && !coming && !feeding)
  body.toggle('tooled', Boolean(picking || tool && !liesBeside(tool)))
  body.toggle('picking', Boolean(picking))
  body.toggle('circling', liesBeside(tool))
  const isShown = Boolean(version || coming) && !tool && !batch, isUpright = ratio < .98, low = (isShown || liesBeside(tool)) && !desk.open && isLow(ratio, desk.turning && !isUpright), beside = low && isPane() && !(desk.turning && isUpright)
  body.toggle('tall', (isShown || tool === 'gradeOn' && innerWidth > 560) && isUpright || beside)
  body.toggle('low', low)
  body.toggle('flat', beside)
  body.toggle('upright', low && isUpright)
  const old = stage.querySelector('.view'), of = coming ? '' : desk.sheet?.id
  // a tool in another language would be a new one, without what is drawn on it
  const laid = fill(stage, feeding ? ['feed'] : coming ? ['coming', spoken(), coming.address, coming.unseen] : tool === 'staged' ? tool : tool === 'five' ? [tool, name, spoken()] : wall ? ['wall', name, spoken(), picking] : batch ? ['one', name, spoken(), openedIn(version), version.picture, version.pieces?.[openedIn(version) - 1]?.file] : tool ? [tool, spoken(), name, version.picture, desk.retold] : [spoken(), name, version?.state, version?.picture, version?.trouble, drawing(version), isGone(version, name), version?.pieces, desk.circle, desk.cards.length, Boolean(desk.opened), isYours(version) && [Boolean(outside()), outside()?.paper().key]], () => !desk.opened ? [] : feeding ? feed() : coming ? onItsWay(coming) : !version && !tool ? blank() : tool ? withTool(tool, version, name) : wall ? wallOf(version) : batch ? one(version, openedIn(version) || 1) : picture(version, name))
  const next = laid && old && stage.querySelector('.view')
  if (next && (!lay.of || lay.of === of) && Math.abs(ratio / lay.ratio - 1) < .1) staysOver(old, next)
  lay = { of, ratio }
  leaveRoom()
  const sheet = stage.firstElementChild
  if (sheet && !feeding) (version || tool || coming) && !desk.turning && !desk.connecting && !desk.hand && !liesBeside(tool) && (toolOn() || !noted && !question()) && !isYours(version) && !document.body.classList.contains('offered') ? sheet.dataset.lamp = drawing(version) || coming ? .85 : .5 : delete sheet.dataset.lamp
  if (tool === 'five' || picking) sheet.dataset.lamp = 1
  if (tool !== 'five' && !batch && drawing(version) && stage.querySelector('.run')) follow(version)
})

/** What is made of a picture lies in its shape until it is there itself. */
function shapeBelow(version) {
  const from = version?.source && !isGrown(version) && takesPicture(version) && desk.sheet.versions.find(({ id }) => id === version.source)
  return from?.width ? from.width / from.height : from && measured[nameOf(desk.sheet.id, from.id) + from.picture]
}

const takesPicture = version => !onlyWords(desk.cards.find(card => card.id === version.card) ?? { takes: {} })

const paper = () => h('div', { class: 'paper' })

function blank() {
  return h('section', { class: 'sheet blank' }, paper(), h('div', { class: 'frame', 'data-pen': 'frame' },
    h('p', {}, say('desk.blank.paper')), h('p', {}, say('desk.blank.drop')), act('image', say('desk.blank.pick'), { onclick: choosePicture })))
}

function withTool(tool, version, name) {
  const over = {
    staged, five: () => strip(version),
    slipOn: () => slipOver(version, name), lampOn: () => lampOver(version, name), lettersOn: () => lettersOver(version, name, widest()), coloursOn: () => coloursOver(version),
    ...Object.fromEntries(Object.entries({ partsOn: partsOver, largerOn: largerOver, paperOn: beyondOver, gradeOn: gradeOver, movesOn: movesOver, rowOn: rowOver, apartOn: liftingOver, keepsOn: keepOver }).map(([its, over]) => [its, () => {
      const laid = over(version, name, widest(), cardOf(tool), () => hold(its, ''))
      return besides(laid, laid.leave ?? (() => hold(its, '')))
    }])),
    savingOn: () => savingOver(version, pictureAt(name, version.picture, widest()))
  }
  if (liesBeside(tool)) return h('section', { class: `sheet picture on-top ${tool === 'paperOn' ? 'papered' : 'slipped'}` }, over[tool](), paper())
  const laid = over[tool](), gives = ['lampOn', 'lettersOn', 'coloursOn'].includes(tool) && giveAct(cardOf(tool))
  if (gives) laid.shadowRoot.querySelector('.top .acts').prepend(gives)
  return h('section', { class: `sheet picture with-tool on-top ${KIND[tool]}` }, laid, paper())
}

/** One's own picture lies there at once, from the file the browser has. What the browser cannot show is named. */
function onItsWay(coming) {
  return h('section', { class: 'sheet picture' }, paper(),
    h('div', { class: 'head' }, h('h2', {}, say('desk.title.yours')), h('div', { class: 'acts' }, h('span', { class: 'quiet', role: 'status' }, say('desk.arriving')))),
    h('div', { class: 'view' }, coming.unseen ? h('div', { class: 'told-so' }, h('p', {}, coming.title)) : h('img', { src: coming.address, alt: coming.title,
      onload: event => { coming.ratio = event.target.naturalWidth / event.target.naturalHeight; show() }, onerror: () => { coming.unseen = true; show() } })),
    h('div', { class: 'run unsure', 'data-pen': 'run', role: 'progressbar', 'aria-label': say('desk.arriving') }))
}

/** Nothing is drawn by itself here: what the person does next stands where the picture will be. */
function waits() {
  const its = outside()?.paper().make() ?? [h('p', {}, say('addons.off_now')), act('more', say('drawers.pack'), { onclick: () => openDrawer('packs') })]
  return h('section', { class: 'sheet picture waits' }, paper(), h('div', { class: 'head' }), h('div', { class: 'view none' }, h('div', { class: 'frame', 'data-pen': 'frame' }, its)))
}

function picture(version, name) {
  if (isYours(version)) return waits()
  if (solidOf(version) && !isGone(version, name)) {
    const { head, view, below } = solidOn(version)
    return h('section', { class: 'sheet picture solid' }, paper(), h('div', { class: 'head' }, h('div', { class: 'acts' }, ...head)), view, below)
  }
  const done = version.state === 'done' && !isGone(version, name)
  const mover = desk.cards.find(card => card.envelope === 'move' && !card.own && takes(card, 'start')), circle = desk.cards.find(card => card.id === desk.circle)
  const large = isLarger(version) && !isGone(version, name), further = done && isGrown(version), drawnOver = isOver(version) && !isGone(version, name), moves = done && filmOf(version), apart = done && isApart(version)
  return h('section', { class: `sheet picture ${drawnOver || large || further || apart || isStill(version) ? 'with-words' : ''}` }, paper(),
    h('div', { class: 'head' }, act('back', say('batch.back.one'), { class: 'to-feed', onclick: toFeed }), done && (moves ? h('h2', {}, say('clip.title.moving')) : !drawnFromWords(version) && h('h2', {}, say(stageOf(version) ? 'stage.title' : 'desk.title.yours'))), h('div', { class: 'acts' }, ...(drawing(version) ? [h('span', { class: 'quiet left', role: 'status' })] : done ? [
      act('save', say('desk.save'), desk.offers.has('save_as') ? { onclick: save } : { href: pictureAt(name, version.picture), download: version.picture.split('/').at(-1) }),
      moves ? act('image', say('clip.keep_frame'), { onclick: () => keepFrame(version) }) : stageOf(version) && !version.card ? null : isLettered(version) ? act('pen', say('lettering.change'), { onclick: () => take(desk.lettering) }) : circle && act('circle', circle.name, { onclick: () => take(circle.id) }),
      large ? null : stageOf(version) ? act('solid', say('stage.open'), { onclick: () => setUp(desk.sheet.id, version.id) }) : mover && act('move', mover.name, { onclick: () => take(moves && takesPicture(version) ? version.card : mover.id) })
    ] : []))),
    seen(version, name), h('div', { class: 'under' }), large ? grown(version) : further ? grownTold(version) : apart ? layersTold(version) : drawnOver && saidOf(version), isStill(version) && still(version),
    drawing(version) && h('div', { class: 'run', 'data-pen': 'run', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') }))
}

function seen(version, name) {
  if (version.state === 'done' && isGone(version, name)) return h('div', { class: 'view' }, toldSo(h('p', {}, say('desk.picture_gone')), h('button', { type: 'button', class: 'key', onclick: redraw }, say('desk.redraw'))))
  if (version.state === 'done' && filmOf(version)) return film(version, widest())
  if (version.state === 'done') {
    const whole = h('a', { href: pictureAt(name, version.picture), target: '_blank', 'aria-label': say('desk.full_size'), onclick: event => { if (desk.open || desk.turning || desk.connecting) { event.preventDefault(); Object.assign(desk, { open: '', turning: false, connecting: false, letterOut: false }); show() } } }, h('img', {
      src: pictureAt(name, version.picture, widest()), alt: version.idea,
      onload: event => { measured[name + version.picture] = event.target.naturalWidth / event.target.naturalHeight; show() },
      onerror: () => { gone.add(name + version.picture); show() }
    }))
    return h('div', { class: 'view' }, isLarger(version) ? magnified(version, name, whole) : isOver(version) ? over(version, whole, widest()) : isGrown(version) ? grownOver(version, whole) : isApart(version) ? layersOver(version, whole) : hasWeight(version) ? [whole, weighing(version)] : whole)
  }
  if (isBroken(version)) return broken(version)
  if (isGrown(version)) return growing(version)
  const from = version.settings.begins
  if (from) return h('div', { class: 'view soft' }, h('img', { class: 'growing', alt: '', src: `${pictureAt(nameOf(desk.sheet.id, from.version), from.files[0].replace(/ \[output\]$/, ''), 640)}&number=${from.numbers[0]}` }))
  const before = [...desk.sheet.versions].reverse().find(other => other.picture && (!version.source || other.id === version.source))
  const thicker = stays(version, before)
  if (thicker) return h('div', { class: 'view' }, thicker)
  return h('div', { class: `view ${before ? 'soft' : 'none'}` }, h('img', { class: 'growing', alt: '', ...(before ? { src: pictureAt(nameOf(desk.sheet.id, before.id), before.picture, widest()) } : { hidden: true }) }))
}

/** The picture did not come. The one before it stays where it lay, and what happened is told below it. */
function broken(version) {
  const under = pictureUnder(version), words = version.state === 'failed' ? troubled(leftToSay(version, told(version.trouble))) : [h('p', {}, say('desk.stopped'))]
  if (!under) return h('div', { class: 'view' }, toldSo(...words))
  return h('div', { class: 'view stayed-on' }, h('img', { alt: under.idea, src: pictureAt(nameOf(desk.sheet.id, under.id), under.picture, widest()) }), toldSo(...words, act('back', say('knobs.back'), { onclick: () => putOnTop(under.id) })))
}

const toldSo = (...inside) => h('div', { class: 'told-so' }, ...inside)

export let besideSlip = null
let put = null
/** The way out of the tool that lies beside the picture. */
export const leave = () => put?.()
const slipOver = (version, name) => {
  const laid = slip({
    begun: begun('slipOn', name), picture: pictureAt(name, version.picture, widest()), words: desk.next.trim(), say, ways: waysToChange(version), away: () => hold('slipOn', ''), done: given => changePlace(version, given)
  })
  besideSlip = laid.words
  put = () => hold('slipOn', '')
  return laid
}

/** What a tool shows beside the picture lies on the sheet with the words. */
function besides({ picture, beside }, away) {
  besideSlip = beside
  put = away
  return picture
}

function lampOver(version, name) {
  let unlit = version.id
  return lamp({
    begun: begun('lampOn', name), shape: version.width / version.height, name: nameOfTool('lampOn'), say, away: () => hold('lampOn', ''), letter: askForLight, answered: lampsInAnswer,
    async take(wait) {
      const taken = await takeLamp(version, wait)
      if (!taken) return null
      unlit = taken.version
      const asItIs = taken.width * taken.height < 9e6 && /\.(png|jpe?g|webp|avif)$/i.test(taken.file)
      return { ...taken, picture: pictureAt(taken.name, taken.file, asItIs ? 0 : widest()) }
    },
    shine: given => shine(unlit, given), keep: given => keepLight(unlit, given)
  })
}

/** The picture grows without the sheet being laid again. */
function follow(version) {
  const its = progressOf(version), unread = isUnread(version)
  if (its && unread) its.since = Date.now()  // the seconds of a drawing begin when its words are read
  const { share = 0, since = Date.now(), began = 0, expected = 0, preview, doing } = its ?? {}
  const seconds = (Date.now() - since) / 1000
  const left = share - began > .08 ? seconds * (1 - share) / (share - began) : expected * (1 - began) - seconds
  const run = stage.querySelector('.run')
  run.style.setProperty('--share', share)
  run.setAttribute('aria-valuenow', Math.round(share * 100))
  stage.querySelector('.left').textContent = version.state === 'waiting' ? say('desk.in_line') : unread ? say('words.doing') : [doing && say(doing), left < 5 ? say(share < .6 ? 'desk.drawing' : 'desk.left.soon') : timeLeft(left)].filter(Boolean).join('  ')
  const growing = stage.querySelector('.growing')
  if (growing && preview && growing.dataset.number !== String(preview)) {
    growing.dataset.number = preview
    growing.src = `/underlight/preview/${desk.sheet.id}?number=${preview}`
    growing.onload = () => { growing.hidden = false; if (!growing.parentElement.matches('.grows')) growing.parentElement.className = 'view soft' }
  }
}

export function timeLeft(seconds) {
  if (!(seconds > 0)) return say('desk.drawing')
  if (seconds < 5) return say('desk.left.soon')
  if (seconds >= 7200) return say('desk.left.hours', { count: Math.round(seconds / 3600) })
  return seconds < 90 ? say('desk.left.seconds', { count: Math.ceil(seconds / 5) * 5 }) : say('desk.left.minutes', { count: Math.round(seconds / 60) })
}

export function troubled(trouble) {
  const repairs = trouble.repairs.filter(offered => desk.offers.has(offered.do))
  const page = URL.parse(trouble.facts?.page ?? '')
  return [h('p', {}, trouble.say), exactly(trouble), page?.protocol === 'https:' && h('a', { href: page.href, target: '_blank', rel: 'noreferrer' }, page.hostname), trouble.facts?.files && h('details', { class: 'files' }, h('summary', {}, say('desk.lack.which')), h('span', {}, trouble.facts.files)), repairs.length > 0 && h('div', { class: 'choices' },
    ...repairs.map((offered, place) => h('button', { type: 'button', class: place ? 'key low' : 'key', onclick: () => repair(trouble, offered, openDrawer) }, offered.say))), mends()]
}

let noted = false, calling = false

/** What is asked and what went wrong stands on the sheet with the words, never over the picture. */
function showNotes() {
  // a sheet that comes or goes moves the picture, and with it the line that is being drawn on it
  if (isDown() && (inHand() || desk.turning)) return
  const version = top(), notes = $('notes')
  const has = document.body.classList, asked = has.contains('tall') && !has.contains('flat') && version ? null : question(), doubts = open().filter(one => !outside()?.answers?.(one))
  const trouble = desk.trouble && !(version?.trouble && version.trouble.code === desk.trouble.code) ? told(desk.trouble) : null
  noted = Boolean(desk.closed || desk.busy || trouble || doubts.length || asked) && (!desk.firstStart || desk.closed)
  // that ComfyUI is busy passes by itself and takes nothing away that somebody has just opened
  const calls = noted && Boolean(desk.closed || trouble || doubts.length || asked)
  if (calls && !calling) Object.assign(desk, { open: '' })
  calling = calls
  document.body.classList.toggle('noted', noted)
  fill(notes, [spoken(), noted, desk.closed, desk.busy, trouble, doubts.map(one => one.id), questionKey(asked), trouble && stageKey('mend')], () => !noted ? [] : [
    desk.closed && h('div', { class: 'note' }, h('p', {}, known('desk.closed') ? say('desk.closed') : 'ComfyUI is closed.')),
    desk.busy && !desk.closed && h('div', { class: 'note', role: 'status' }, h('p', {}, known('desk.busy') ? say('desk.busy') : 'ComfyUI is busy.')),
    ...doubts.map(question => h('div', { class: 'note', role: 'group' }, h('p', {}, question.who && h('b', {}, question.who), question.question), h('div', { class: 'choices' },
      h('button', { type: 'button', class: 'key', onclick: () => reply(question, { yes: true }) }, say('desk.yes')),
      h('button', { type: 'button', class: 'key low', onclick: () => reply(question, { yes: false }) }, say('desk.no'))))),
    asked && h('div', { class: 'asks-you', role: 'group' }, ...askedBy(asked)),
    trouble && h('div', { class: 'note', role: 'alert' }, ...troubled(trouble), h('button', { type: 'button', class: 'key low', onclick: dismiss }, say('desk.close')))
  ])
}

export const widest = () => Math.min(2560, Math.ceil(table.clientWidth * devicePixelRatio / 320) * 320)
