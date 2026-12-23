import { $, fill, h } from './dom.js'
import { known, say, spoken, told } from './server.js'
import { desk, nameOf, pictureAt, show, top, view } from './state.js'
import { again, askForLight, changePlace, flip, holdLamp, keepLight, lampsInAnswer, laySlip, progressOf, redraw, repair, reply, shine, stop, takeLamp, waysToChange } from './actions.js'
import { openDrawer } from './drawer.js'
import { pickOne, tried, valueOf } from './dials.js'
import { slip } from './slip/slip.js'
import { lamp } from './lamp/lamp.js'
import { letterButton, lettersOver } from './lettering/mount.js'
import { coloursOver, drawingTools, moreFiles } from './colours/hook.js'
import './colours/drop.js'
import { saveButton, savingOver } from './saving/mount.js'
import { staged, stageButton } from './stage/mount.js'

const WIDE = 1216 / 832
const measured = {}
const gone = new Set()
const isGone = (version, name) => gone.has(name + version?.picture)

const table = $('table')
const stack = h('div', { class: 'stack' })
table.append(stack)

view(() => {
  showNotes()
  table.hidden = desk.firstStart || !desk.opened
  if (table.hidden) return
  if (staged()) {
    stack.className = 'stack spread'
    return fill(stack, ['staged'], () => h('div', { class: 'sheet on-top' }, staged()))
  }
  const version = top()
  const name = version ? nameOf(desk.sheet.id, version.id) : ''
  const older = Math.min((desk.sheet?.versions.length ?? 1) - 1, 2)
  stack.style.setProperty('--shape', measured[name] ?? (version?.width ? version.width / version.height : (valueOf('width') / valueOf('height') || WIDE)))
  const slipped = Boolean(name) && desk.slipOn === name + version.picture
  const lamped = Boolean(name) && desk.lampOn === name + version.picture
  const lettered = Boolean(name) && desk.lettersOn === name + version.picture
  const coloured = Boolean(name) && desk.coloursOn === name + version.picture
  stack.classList.toggle('slipped', slipped)
  stack.classList.toggle('coloured', coloured)
  stack.classList.toggle('lamped', lamped)
  const leaving = Boolean(name) && desk.savingOn === name + version.picture
  stack.classList.toggle('spread', lettered || leaving)
  // a slip in another language would be a new one, without what is drawn on it
  fill(stack, [slipped || spoken(), name, older, version?.state, version?.picture, version?.trouble, isGone(version, name), slipped, lamped, lettered, leaving, coloured, desk.linesOn, coloured ? 0 : version?.pieces, Boolean(desk.circle), desk.light, desk.lettering], () => [
    ...Array.from({ length: older }, (_, place) => h('div', { class: `sheet under-${older - place}` })),
    h('div', { class: `sheet on-top ${version?.state ?? ''}` }, ...(slipped ? [slipOver(version, name)] : lamped ? [lampOver(version, name)] : lettered ? [lettersOver(version, name, widest())] : leaving ? [savingOver(version, pictureAt(name, version.picture, widest()))] : coloured ? [coloursOver(version)] : [picture(version, name), foot(version, name)])),
    h('div', { class: 'pegs', 'aria-hidden': 'true' }, h('span'), h('span'), h('span'))
  ])
  if (version && ['waiting', 'drawing'].includes(version.state)) follow(version, name)
})

function picture(version, name) {
  if (!version) return h('div', { class: 'picture' })
  if (version.state === 'done' && isGone(version, name)) return h('div', { class: 'picture said-so' }, h('p', {}, say('desk.picture_gone')), h('button', { type: 'button', class: 'main', onclick: redraw }, say('desk.redraw')))
  if (tried(version).length) return sideBySide(version, name)
  if (version.state === 'done') {
    return h('a', { class: 'picture', href: pictureAt(name, version.picture), target: '_blank', 'aria-label': say('desk.full_size') }, h('img', {
      src: pictureAt(name, version.picture, widest()), alt: version.idea,
      onload: event => { measured[name] = event.target.naturalWidth / event.target.naturalHeight; stack.style.setProperty('--shape', measured[name]) },
      onerror: () => { gone.add(name + version.picture); show() }
    }))
  }
  if (version.state === 'failed') return h('div', { class: 'picture said-so' }, ...troubled({ ...told(version.trouble), lies: true }))
  if (version.state === 'stopped') return h('div', { class: 'picture said-so' }, h('p', {}, say('desk.stopped')), h('button', { type: 'button', class: 'main', onclick: redraw }, say('desk.redraw')))
  return h('div', { class: 'picture' }, h('img', { class: 'growing', alt: '', hidden: true }), h('div', { class: 'line', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') }))
}

/** Several values of one setting. Each picture shows itself when it is there; one press goes on with it. */
function sideBySide(version, name) {
  return h('div', { class: 'picture side-by-side' }, ...tried(version).map((piece, place) => {
    const value = Object.entries(piece.facts).filter(([name]) => name !== 'style').map(([, value]) => value).join(' × ')
    return h('figure', {}, piece.file ? h('img', { src: `${pictureAt(name, piece.file, 640)}&number=${place + 1}`, alt: value }) : h('div', { class: 'to-come' }),
      h('figcaption', {}, h('span', {}, value), piece.file && h('button', { type: 'button', 'aria-label': `${say('desk.pick_one')}: ${value}`, onclick: () => pickOne(version.id, place + 1) }, say('desk.pick_one'))))
  }), ['waiting', 'drawing'].includes(version.state) && [h('img', { class: 'growing', alt: '', hidden: true }), h('div', { class: 'line', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-label': say('desk.drawing') })])
}

const slipOver = (version, name) => slip({
  picture: pictureAt(name, version.picture, widest()), say, ways: waysToChange(version), away: () => laySlip(''), done: given => changePlace(version, given)
})

function lampOver(version, name) {
  let unlit = version.id
  return lamp({
    shape: version.width / version.height, say, away: () => holdLamp(''), letter: askForLight, answered: lampsInAnswer,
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

function foot(version, name) {
  if (!version) return null
  if (['waiting', 'drawing'].includes(version.state)) return h('footer', {}, h('p', { class: 'left' }), h('button', { type: 'button', onclick: () => stop(desk.sheet.id) }, say('desk.stop')))
  if (version.state !== 'done' || isGone(version, name) || tried(version).length) return null
  return h('footer', {}, 'seed' in version.settings && h('button', { type: 'button', onclick: again }, say('desk.again')),
    desk.circle && h('button', { type: 'button', id: 'change-place', onclick: () => laySlip(name + version.picture) }, say('desk.change_place')),
    desk.light && h('button', { type: 'button', id: 'hold-lamp', onclick: () => holdLamp(name + version.picture) }, say('desk.hold_lamp')),
    letterButton(version, name),
    stageButton(version),
    ...drawingTools(version, name), ...moreFiles(version),
    saveButton(version, name))
}

/** The picture grows without the sheet being laid again. */
function follow(version, name) {
  const { share = 0, since = Date.now(), began = 0, expected = 0, preview } = progressOf(version) ?? {}
  const seconds = (Date.now() - since) / 1000
  const left = share - began > .08 ? seconds * (1 - share) / (share - began) : expected * (1 - began) - seconds
  const line = stack.querySelector('.line')
  line.style.setProperty('--share', share)
  line.setAttribute('aria-valuenow', Math.round(share * 100))
  stack.querySelector('.left').textContent = version.state === 'waiting' ? say('desk.in_line') : timeLeft(left)
  const growing = stack.querySelector('.growing')
  if (preview && !tried(version).length && growing.dataset.number !== String(preview)) {
    growing.dataset.number = preview
    growing.src = `/underlight/preview/${desk.sheet.id}?number=${preview}`
    growing.onload = () => { growing.hidden = false }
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
    ...repairs.map((offered, place) => h('button', { type: 'button', class: place ? '' : 'main', onclick: () => repair(trouble, offered, openDrawer) }, offered.say)),
    !repairs.length && trouble.lies && h('button', { type: 'button', class: 'main', onclick: redraw }, say('desk.redraw')))]
}

function showNotes() {
  const version = top()
  const trouble = desk.trouble && !(version?.trouble && version.trouble.code === desk.trouble.code) ? told(desk.trouble) : null
  const notes = $('notes')
  notes.hidden = desk.firstStart && !desk.closed
  fill(notes, [spoken(), desk.closed, trouble, desk.questions.map(question => question.id)], () => [
    desk.closed && h('div', { class: 'note' }, h('p', {}, known('desk.closed') ? say('desk.closed') : 'ComfyUI is closed.')),
    ...desk.questions.map(question => h('div', { class: 'note', role: 'group' }, h('p', {}, question.question), h('div', { class: 'choices' },
      h('button', { type: 'button', class: 'main', onclick: () => reply(question, true) }, say('desk.yes')),
      h('button', { type: 'button', onclick: () => reply(question, false) }, say('desk.no'))))),
    trouble && h('div', { class: 'note', role: 'alert' }, ...troubled(trouble), h('button', { type: 'button', class: 'away', 'aria-label': say('desk.close'), onclick: () => { desk.trouble = null; show() } }))
  ])
}

const widest = () => Math.min(2560, Math.ceil(table.clientWidth * devicePixelRatio / 320) * 320)

stack.addEventListener('click', event => { if (event.target.closest('.under-1, .under-2')) flip(-1) })
