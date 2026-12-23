import { $, fill, h } from './dom.js'
import { known, say, sentences, spoken, told } from './server.js'
import { desk, drawnFromWords, filmOf, isWall, nameOf, pictureAt, show, top, view } from './state.js'
import { askForLight, changePlace, keepLight, lampsInAnswer, progressOf, redraw, repair, reply, shine, takeLamp, waysToChange } from './actions.js'
import { openDrawer } from './drawer.js'
import { tried, valueOf } from './dials.js'
import { pickOne } from './rulers.js'
import { slip } from './slip/slip.js'
import { lamp } from './lamp/lamp.js'
import { lettersOver } from './lettering/mount.js'
import { coloursOver } from './colours/hook.js'
import { choosePicture } from './colours/drop.js'
import { savingOver } from './saving/mount.js'
import { setUp, staged, stageOf } from './stage/mount.js'
import { solidOf, solidOn } from './turntable/mount.js'
import { isOver, over, told as saidOf } from './moved/moved.js'
import { partsOver } from './finish/parts.js'
import { closer, closeUp, isClose, isLarger, largerOver } from './finish/larger.js'
import { act } from './sign.js'
import { isYours, outside } from './outside.js'
import { askedBy, question, questionKey } from './guest.js'
import { wallOf } from './wall/wall.js'
import { film, keepFrame } from './clip/film.js'
import { movesOver } from './clip/moves.js'
import { rowOver } from './clip/row.js'
import { keepOver } from './clip/keep.js'
import { cardOf, hold, liesBeside, save, take, takes, toolOn } from './taking.js'

const WIDE = 1216 / 832
const measured = {}
const gone = new Set()
const isGone = (version, name) => gone.has(name + version?.picture)
const drawing = version => ['waiting', 'drawing'].includes(version?.state)

const table = $('table'), stage = $('stage'), root = document.documentElement
const KIND = { slipOn: 'slipped', lampOn: 'lamped', lettersOn: 'spread', coloursOn: 'coloured', savingOn: 'spread', staged: 'spread' }

view(() => {
  showNotes()
  table.hidden = desk.firstStart
  if (table.hidden) return
  const version = top(), coming = desk.bringing, name = version ? nameOf(desk.sheet.id, version.id) : '', tool = staged() ? 'staged' : version?.state === 'done' ? toolOn() : ''
  const wall = !tool && !coming && isWall(version)
  const ratio = wall ? WIDE : coming?.ratio ?? measured[name + version?.picture] ?? (version?.width ? version.width / version.height : (outside()?.ratio?.() || (desk.card && valueOf('width') / valueOf('height')) || WIDE))
  root.style.setProperty('--ratio', ratio)
  const body = document.body.classList
  body.toggle('rest', !version && !tool && !coming)
  body.toggle('tooled', Boolean(tool) && !liesBeside(tool))
  body.toggle('circling', liesBeside(tool))
  body.toggle('tall', Boolean(version || coming) && !tool && ratio < .98)
  // a tool in another language would be a new one, without what is drawn on it
  fill(stage, coming ? ['coming', spoken(), coming.address, coming.unseen] : tool === 'staged' ? tool : wall ? ['wall', name, spoken()] : [tool || spoken(), name, version?.state, version?.picture, version?.trouble, isGone(version, name), tool, version?.pieces, isLarger(version) && isClose(version), desk.circle, desk.cards.length, Boolean(desk.opened), isYours(version) && [Boolean(outside()), outside()?.paper().key]], () => !desk.opened ? [] : coming ? onItsWay(coming) : !version && !tool ? blank() : tool ? withTool(tool, version, name) : wall ? wallOf(version) : picture(version, name))
  const sheet = stage.firstElementChild
  if (sheet) (version || tool || coming) && !desk.turning && !desk.connecting && !desk.hand && !noted && !question() && !isYours(version) && !document.body.classList.contains('offered') ? sheet.dataset.lamp = drawing(version) || coming ? .85 : .5 : delete sheet.dataset.lamp
  if (drawing(version)) follow(version)
})

const paper = () => h('div', { class: 'paper' })

function blank() {
  return h('section', { class: 'sheet blank pegged' }, paper(), h('div', { class: 'frame', 'data-pen': 'frame' },
    h('p', {}, say('desk.blank.paper')), h('p', {}, say('desk.blank.drop')), act('image', say('desk.blank.pick'), { onclick: choosePicture })))
}

function withTool(tool, version, name) {
  const over = {
    staged,
    slipOn: () => slipOver(version, name), lampOn: () => lampOver(version, name), lettersOn: () => lettersOver(version, name, widest()), coloursOn: () => coloursOver(version),
    partsOn: () => besides(partsOver(version, name, widest(), cardOf(tool), () => hold('partsOn', ''))), largerOn: () => besides(largerOver(version, name, widest(), cardOf(tool), () => hold('largerOn', ''))),
    ...Object.fromEntries(Object.entries({ movesOn: movesOver, rowOn: rowOver, keepsOn: keepOver }).map(([its, over]) => [its, () => besides(over(version, name, widest(), cardOf(tool), () => hold(its, '')))])),
    savingOn: () => savingOver(version, pictureAt(name, version.picture, widest()))
  }
  if (liesBeside(tool)) return h('section', { class: 'sheet picture pegged on-top slipped' }, over[tool](), paper())
  return h('section', { class: `sheet picture with-tool on-top ${KIND[tool]}` }, over[tool](), paper())
}

/** One's own picture lies there at once, from the file the browser has. What the browser cannot show is named. */
function onItsWay(coming) {
  return h('section', { class: 'sheet picture pegged' }, paper(),
    h('div', { class: 'head' }, h('h2', {}, say('desk.title.yours')), h('div', { class: 'acts' }, h('span', { class: 'quiet', role: 'status' }, say('desk.arriving')))),
    h('div', { class: 'view' }, coming.unseen ? h('div', { class: 'told-so' }, h('p', {}, coming.title)) : h('img', { src: coming.address, alt: coming.title,
      onload: event => { coming.ratio = event.target.naturalWidth / event.target.naturalHeight; show() }, onerror: () => { coming.unseen = true; show() } })),
    h('div', { class: 'run unsure', 'data-pen': 'run', role: 'progressbar', 'aria-label': say('desk.arriving') }))
}

/** Nothing is drawn by itself here: what the person does next stands where the picture will be. */
function waits() {
  const its = outside()?.paper().make() ?? [h('p', {}, say('addons.off_now')), act('more', say('drawers.pack'), { onclick: () => openDrawer('packs') })]
  return h('section', { class: 'sheet picture pegged waits' }, paper(), h('div', { class: 'head' }), h('div', { class: 'view none' }, h('div', { class: 'frame', 'data-pen': 'frame' }, its)))
}

function picture(version, name) {
  if (isYours(version)) return waits()
  if (solidOf(version) && !isGone(version, name)) {
    const { head, view, below } = solidOn(version)
    return h('section', { class: 'sheet picture pegged solid' }, paper(), h('div', { class: 'head' }, h('div', { class: 'acts' }, ...head)), view, below)
  }
  const done = version.state === 'done' && !isGone(version, name) && !tried(version).length
  const mover = desk.cards.find(card => card.envelope === 'move' && !card.own && takes(card, 'start')), circle = desk.cards.find(card => card.id === desk.circle)
  const large = isLarger(version) && !isGone(version, name), drawnOver = isOver(version) && !isGone(version, name), moves = done && filmOf(version)
  return h('section', { class: `sheet picture pegged ${drawnOver ? 'with-words' : ''}` }, paper(),
    h('div', { class: 'head' }, done && (moves ? h('h2', {}, say('clip.title.moving')) : !drawnFromWords(version) && h('h2', {}, say(stageOf(version) ? 'stage.title' : 'desk.title.yours'))), h('div', { class: 'acts' }, ...(drawing(version) ? [h('span', { class: 'quiet left', role: 'status' })] : done ? [
      act('save', say('desk.save'), { onclick: save }),
      moves ? act('image', say('clip.keep_frame'), { onclick: () => keepFrame(version) }) : stageOf(version) && !version.card ? null : version.card === desk.lettering ? act('pen', say('lettering.change'), { onclick: () => take(desk.lettering) }) : circle && act('circle', circle.name, { onclick: () => take(circle.id) }),
      large ? act(isClose(version) ? 'image' : 'circle', say(isClose(version) ? 'larger.whole' : 'larger.real_size'), { onclick: () => { closer(version, !isClose(version)); show() } }) : stageOf(version) ? act('solid', say('stage.open'), { onclick: () => setUp(desk.sheet.id, version.id) }) : mover && act('move', mover.name, { onclick: () => take(moves ? version.card : mover.id) })
    ] : []))),
    seen(version, name), h('div', { class: 'under' }), drawnOver && saidOf(version),
    drawing(version) && h('div', { class: 'run', 'data-pen': 'run', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') }))
}

function seen(version, name) {
  if (version.state === 'done' && isGone(version, name)) return h('div', { class: 'view' }, toldSo(h('p', {}, say('desk.picture_gone')), h('button', { type: 'button', class: 'key', onclick: redraw }, say('desk.redraw'))))
  if (version.state === 'done' && filmOf(version)) return film(version, widest())
  if (tried(version).length) return h('div', { class: 'view' }, sideBySide(version, name))
  if (version.state === 'done') {
    const whole = h('a', { href: pictureAt(name, version.picture), target: '_blank', 'aria-label': say('desk.full_size'), onclick: event => { if (desk.open || desk.turning || desk.connecting) { event.preventDefault(); Object.assign(desk, { open: '', turning: false, connecting: false, letterOut: false }); show() } } }, h('img', {
      src: pictureAt(name, version.picture, widest()), alt: version.idea,
      onload: event => { measured[name + version.picture] = event.target.naturalWidth / event.target.naturalHeight; show() },
      onerror: () => { gone.add(name + version.picture); show() }
    }))
    return h('div', { class: 'view' }, isLarger(version) && isClose(version) ? closeUp(version, name) : isOver(version) ? over(version, whole, widest()) : whole)
  }
  if (version.state === 'failed') return h('div', { class: 'view' }, toldSo(...troubled({ ...told(version.trouble), lies: true })))
  if (version.state === 'stopped') return h('div', { class: 'view' }, toldSo(h('p', {}, say('desk.stopped')), h('button', { type: 'button', class: 'key', onclick: redraw }, say('desk.redraw'))))
  const from = version.settings.begins
  if (from) return h('div', { class: 'view soft' }, h('img', { class: 'growing', alt: '', src: `${pictureAt(nameOf(desk.sheet.id, from.version), from.files[0].replace(/ \[output\]$/, ''), 640)}&number=${from.numbers[0]}` }))
  const before = [...desk.sheet.versions].reverse().find(other => other.picture && (!version.source || other.id === version.source))
  return h('div', { class: `view ${before ? 'soft' : 'none'}` }, h('img', { class: 'growing', alt: '', ...(before ? { src: pictureAt(nameOf(desk.sheet.id, before.id), before.picture, 640) } : { hidden: true }) }))
}

const toldSo = (...inside) => h('div', { class: 'told-so' }, ...inside)

/** Several values of one setting. Each picture shows itself when it is there; one press goes on with it. */
function sideBySide(version, name) {
  const going = ['waiting', 'drawing'].includes(version.state)
  return h('div', { class: 'side-by-side' }, ...tried(version).map((piece, place) => {
    if (!piece.file && !going) return null
    const facts = Object.entries(piece.facts).filter(([name]) => name !== 'style'), named = facts.length === 1 && `cards.dial.${facts[0][0]}`
    const value = [named && known(named) && say(named), facts.map(([, value]) => value).join(' × ')].filter(Boolean).join(' ')
    return h('figure', {}, piece.file ? h('img', { src: `${pictureAt(name, piece.file, 640)}&number=${place + 1}`, alt: value }) : h('div', { class: 'to-come' }),
      h('figcaption', {}, h('span', {}, value), piece.file && h('button', { type: 'button', 'aria-label': `${say('desk.pick_one')}: ${value}`, onclick: () => pickOne(version.id, place + 1) }, say('desk.pick_one'))))
  }))
}

export let besideSlip = null
const slipOver = (version, name) => {
  const laid = slip({
    apart: true, picture: pictureAt(name, version.picture, widest()), words: desk.next.trim(), say, ways: waysToChange(version), away: () => hold('slipOn', ''), done: given => changePlace(version, given)
  })
  besideSlip = laid.words
  return laid
}

/** What a tool shows beside the picture lies on the sheet with the words. */
function besides({ picture, beside }) {
  besideSlip = beside
  return picture
}

function lampOver(version, name) {
  let unlit = version.id
  return lamp({
    shape: version.width / version.height, say, away: () => hold('lampOn', ''), letter: askForLight, answered: lampsInAnswer,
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
  const { share = 0, since = Date.now(), began = 0, expected = 0, preview, doing } = progressOf(version) ?? {}
  const seconds = (Date.now() - since) / 1000
  const left = share - began > .08 ? seconds * (1 - share) / (share - began) : expected * (1 - began) - seconds
  const run = stage.querySelector('.run')
  run.style.setProperty('--share', share)
  run.setAttribute('aria-valuenow', Math.round(share * 100))
  stage.querySelector('.left').textContent = version.state === 'waiting' ? say('desk.in_line') : [doing && say(doing), timeLeft(left)].filter(Boolean).join('  ')
  const growing = stage.querySelector('.growing')
  if (growing && preview && growing.dataset.number !== String(preview)) {
    growing.dataset.number = preview
    growing.src = `/underlight/preview/${desk.sheet.id}?number=${preview}`
    growing.onload = () => { growing.hidden = false; growing.parentElement.className = 'view soft' }
  }
}

export function timeLeft(seconds) {
  if (!(seconds > 0)) return say('desk.drawing')
  if (seconds < 5) return say('desk.left.soon')
  return seconds < 90 ? say('desk.left.seconds', { count: Math.ceil(seconds / 5) * 5 }) : say('desk.left.minutes', { count: Math.round(seconds / 60) })
}

function troubled(trouble) {
  const repairs = trouble.repairs.filter(offered => desk.offers.has(offered.do))
  const page = URL.parse(trouble.facts?.page ?? '')
  return [h('p', {}, trouble.say), page?.protocol === 'https:' && h('a', { href: page.href, target: '_blank', rel: 'noreferrer' }, page.hostname), (repairs.length > 0 || trouble.lies) && h('div', { class: 'choices' },
    ...repairs.map((offered, place) => h('button', { type: 'button', class: place ? 'key low' : 'key', onclick: () => repair(trouble, offered, openDrawer) }, offered.say)),
    !repairs.length && trouble.lies && h('button', { type: 'button', class: 'key', onclick: redraw }, say('desk.redraw')))]
}

let noted = false

/** What is asked and what went wrong stands on the sheet with the words, never over the picture. */
function showNotes() {
  const version = top(), notes = $('notes')
  const asked = document.body.classList.contains('tall') && version ? null : question(), doubts = desk.questions.filter(one => !one.choices && !outside()?.answers?.(one))
  const trouble = desk.trouble && !(version?.trouble && version.trouble.code === desk.trouble.code) ? told(desk.trouble) : null
  const before = noted
  noted = Boolean(desk.closed || desk.busy || trouble || doubts.length || asked) && (!desk.firstStart || desk.closed)
  if (noted && !before) Object.assign(desk, { open: '' })
  document.body.classList.toggle('noted', noted)
  fill(notes, [spoken(), noted, desk.closed, desk.busy, trouble, doubts.map(one => one.id), questionKey(asked)], () => !noted ? [] : [
    desk.closed && h('div', { class: 'note' }, h('p', {}, known('desk.closed') ? say('desk.closed') : 'ComfyUI is closed.')),
    desk.busy && !desk.closed && h('div', { class: 'note', role: 'status' }, h('p', {}, known('desk.busy') ? say('desk.busy') : 'ComfyUI is busy.')),
    ...doubts.map(question => h('div', { class: 'note', role: 'group' }, h('p', {}, question.who && h('b', {}, question.who), question.question), h('div', { class: 'choices' },
      h('button', { type: 'button', class: 'key', onclick: () => reply(question, { yes: true }) }, say('desk.yes')),
      h('button', { type: 'button', class: 'key low', onclick: () => reply(question, { yes: false }) }, say('desk.no'))))),
    asked && h('div', { class: 'asks-you', role: 'group' }, ...askedBy(asked)),
    trouble && h('div', { class: 'note', role: 'alert' }, ...troubled(trouble), h('button', { type: 'button', class: 'key low', onclick: () => { desk.trouble = null; show() } }, say('desk.close')))
  ])
}

export const widest = () => Math.min(2560, Math.ceil(table.clientWidth * devicePixelRatio / 320) * 320)
