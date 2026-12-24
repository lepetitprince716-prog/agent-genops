import { app } from '/scripts/app.js'
import { isLaidOut } from './aside.js'
import { ask, remember, say } from './hub.js'
import { moment, follow } from './moment.js'
import { own } from './own.js'
import { bare } from './plan.js'
import { layAgain } from './place.js'
import { h, sign } from './signs.js'
import { held, shapes } from './choices.js'
import { heed, said } from './said.js'
import * as live from './live.js'
import { facts, isBroken, widget } from './sheet.js'
import { elementOf, front, markOf, named, sheets, standing } from './table.js'

const OWN = 'underlight.own', CIRCLE = 'circle_it'
const act = (name, onclick) => h('button', { type: 'button', className: 'ul-act', onclick }, sign(name), h('span'))
const speak = (button, text) => { if (button.title !== text) button.title = button.ariaLabel = button.lastChild.textContent = text }

/** Whether the values stand open on the sheet one writes on. Remembered in this browser. Until the person chooses they are open beside a chat, and everywhere as soon as there is a picture. */
let opened = localStorage.getItem(OWN), called = false
/** Files, formats and names on the sheets that take or give a picture are nobody's daily business, so there they stay away until asked for. */
const everything = () => opened === '1'
const isOpen = () => called || (opened === null ? 'ulPane' in document.documentElement.dataset || Boolean(said()?.mark.shown) : opened === '1')

const values = act('tune', () => {
  opened = isOpen() ? '0' : '1'
  called = false
  remember(localStorage, OWN, opened)
  show()
  layAgain()
})
/** Somebody else has put values here to be turned. That is no choice of the person, so nothing is remembered. */
export function openValues() {
  if (isOpen()) return
  called = true
  show()
  layAgain()
}
/** The values of the picture in one quiet line, as long as they are put away. */
export const quiet = h('button', { type: 'button', className: 'ul-values', hidden: true, onclick: () => values.click() })
const NAMED = { steps: value => say('editor.steps', { count: value }), sampler: String, scheduler: () => '' }

function tellValues() {
  const names = facts()?.dials ?? [], value = name => widget(name)?.widget.value
  const told = names.filter(name => name !== 'height' && value(name) !== undefined).map(name => {
    const text = name === 'width' ? `${value('width')} × ${value('height')}` : (NAMED[name]?.(value(name)) ?? `${say(`cards.dial.${name}`)} ${value(name)}`)
    return text && h('span', { className: held(name) || (name === 'width' && held('height')) ? 'ul-mine' : '' }, text)
  })
  quiet.replaceChildren(...told.filter(Boolean))
}

const enter = act('inside', () => { const { node } = said(); app.canvas.openSubgraph(node.subgraph, node) })
/** A version somebody else put on the sheet while one writes here. It comes by itself once the field is left, and a press leaves it. */
const news = act('image', () => document.activeElement?.blur())
news.classList.add('ul-came')
function tellNews() {
  const its = live.came()
  news.hidden = !its
  if (its) speak(news, say(its.drawing ? 'desk.came.drawing' : 'desk.came'))
}

/** Another picture in the place of the one that was given: the person's own files, by ComfyUI's own way of bringing one in. */
const given = new WeakMap()
const fileOf = node => elementOf(node)?.querySelector('[data-part=dropdown-upload] input')
const holds = node => named(node) || node.widgets?.some(({ name, value }) => ['image', 'file'].includes(name) && value)
function swapOn(node) {
  if (!given.has(node)) given.set(node, act('swap', () => fileOf(node)?.click()))
  return given.get(node)
}

/** A sheet that waits for a picture nobody has to give, and one that only does its part. What ComfyUI puts on them is not ours to read, so our own words stand there instead. */
const canBring = node => node.type === 'UnderlightExample', isEmpty = node => canBring(node) && !named(node)
const steps = new WeakMap()
function actOn(node) {
  if (!steps.has(node)) steps.set(node, canBring(node) ? act('swap', () => bringTo(node)) : act('inside', () => app.canvas.openSubgraph(node.subgraph, node)))
  return steps.get(node)
}
function bringTo(node) {
  const file = h('input', { type: 'file', accept: 'image/*', onchange: async () => {
    const form = new FormData()
    form.append('image', file.files[0])
    form.append('subfolder', 'underlight')
    const answer = await fetch('/api/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) return void app.extensionManager.toast.add({ severity: 'warn', summary: say('desk.closed'), life: 8000 })
    const { subfolder, name } = await answer.json(), field = node.widgets.find(widget => widget.name === 'picture')
    field.value = `${subfolder}/${name}`
    field.callback?.(field.value)
    app.graph.setDirtyCanvas(true, true)
    show()
    layAgain()
  } })
  file.click()
}
/** Those of the sheets in front that take no words, give nothing and show nothing. */
const quietSteps = now => sheets().filter(({ node, role }) => role === 'step' && node !== now?.node && (isEmpty(node) || node.subgraph))

/** The people and things a picture was given for, each of which can be somebody else. */
const broughtHere = mark => mark.settings?.mark ? [] : sheets().filter(({ node, role }) => role === 'given' && canBring(node) && !fileOf(node))

const save = act('save', keep)
const circle = act('circle', changeOnePlace)

/** The page lays the slip of tracing paper on the picture on top, so the picture that lies here has to be that one. */
async function changeOnePlace() {
  const { sheet, version } = markOf(front()), page = window.open('', 'underlight')
  await ask('put_on_top', { sheet, version }).catch(() => {})
  const address = `/underlight/?card=${CIRCLE}#${sheet}`
  if (page) page.location = address
  else location.assign(address)
}

let saved = null
async function keep() {
  const { sheet, version } = markOf(front())
  if (saved?.version === version) return ask('show_saved', { file: saved.file }).catch(() => {})
  save.disabled = true
  try {
    saved = { ...await ask('save_as', { sheet, version }), version }
  } catch (error) {
    app.extensionManager.toast.add({ severity: 'warn', summary: error.message, life: 8000 })
  }
  save.disabled = false
  show()
}

/** On a narrow sheet the title is worth more than the words beside the signs. A sheet that waits for a picture has room for them under its title. */
const sheetsWide = new ResizeObserver(told => told.forEach(({ target }) => target.querySelector(':scope > .ul-head') && tighten(target.querySelector(':scope > .ul-head'), true)))
const fitted = new WeakMap(), MARGIN = 24, APART = 8

function tighten(strip, anew = false) {
  const sheet = strip.parentElement
  if (sheet) sheetsWide.observe(sheet)
  const title = sheet?.querySelector('[data-part=node-title] .editable-text'), says = [title?.textContent, ...[...strip.children].map(each => each.hidden || each.textContent)].join('|')
  if (!anew && fitted.get(strip) === says) return
  fitted.set(strip, says)
  strip.classList.remove('ul-tight', 'ul-below')
  if (!title) return
  if (title.offsetWidth + strip.offsetWidth + 2 * MARGIN + APART > sheet.offsetWidth) strip.classList.add(strip.matches('.ul-waits') ? 'ul-below' : 'ul-tight')
  sheet.style.setProperty('--ul-signs', strip.matches('.ul-below') ? '0px' : `${strip.offsetWidth}px`)
}

document.fonts.addEventListener('loadingdone', () => document.querySelectorAll('.lg-node > .ul-head').forEach(strip => tighten(strip, true)))

/** The notes of our file while its outermost sheets are in front. */
const outside = () => app.canvas?.graph && app.canvas.graph === front() ? markOf(front()) : null

const cover = document.head.appendChild(document.createElement('style'))
let hides = '', hidden = ''

/** While a value is pulled this runs at every move, and new rules or a question for a size would make the browser work out the whole page each time. */
function show() {
  hides = ''
  lookOver(said(), outside())
  if (hides !== hidden) cover.textContent = hidden = hides
}
function lookOver(now, mark) {
  if (!mark || !document.documentElement.dataset.underlight) return
  showPictures(mark, Boolean(now))
  if (!now) return
  document.documentElement.toggleAttribute('data-ul-values', isOpen())
  const node = `:root[data-underlight-sheet] .lg-node[data-node-id="${now.node.id}"]`
  const rest = `${node} [data-testid=node-widget]:not([data-widget-type=underlight])`
  const more = now.node.widgets.some(({ name, type }) => type !== 'underlight' && name !== now.box.name) || sheets().some(({ role }) => role === 'numbers')
  values.hidden = !more
  enter.hidden = !now.node.subgraph
  values.ariaExpanded = isOpen()
  speak(values, say(isOpen() ? 'editor.own.away' : 'editor.own'))
  speak(enter, say('editor.inside'))
  if (values.isConnected && more && !isOpen()) hides += `${rest} { display: none; }`
  if (!shapes.hidden && now.node.widgets.some(({ name }) => name === 'go')) hides += ` ${node} :is([data-widget-name=shape], [data-widget-name=underlight_shape]) { display: none; }`
  if (now.node.widgets.some(({ name, disabled }) => name === 'underlight_give_back' && disabled)) hides += ` ${node} [data-widget-name=underlight_give_back] { display: none; }`
  if (enter.isConnected && now.node.subgraph) hides += ` ${node} [data-testid=subgraph-enter-button] { display: none; }`
  quiet.hidden = !more || isOpen() || !now.mark.shown
  if (!quiet.hidden) tellValues()
  if (enter.parentElement) tighten(enter.parentElement)
}

/** The words in the heads of the pictures, on every card, whether one writes on it or not. */
function showPictures(mark, canOpen) {
  for (const { node, role } of sheets()) {
    if (role === 'given' ? !fileOf(node) && !named(node) : role !== 'gives' || !canOpen) continue
    const kept = (node.widgets ?? []).filter(isLaidOut).map(({ name }) => `:not([data-widget-name="${CSS.escape(name)}"])`).join('')
    if (!canOpen || !everything()) hides += ` :root[data-underlight-sheet] .lg-node[data-node-id="${node.id}"] :is([data-testid=node-widget]:not([data-widget-type=underlight])${kept},[data-testid=advanced-inputs-button]) { display: none; }`
    if (given.has(node)) speak(given.get(node), say(holds(node) ? 'editor.swap' : 'desk.blank.pick'))
  }
  for (const { node } of quietSteps(said())) {
    hides += bare(node.id, isEmpty(node))
    const its = steps.get(node)
    if (!its) continue
    speak(its, say(isEmpty(node) ? 'desk.blank.pick' : 'editor.inside'))
    its.parentElement?.classList.toggle('ul-waits', isEmpty(node))
    if (its.parentElement) tighten(its.parentElement)
  }
  for (const { node } of broughtHere(mark)) if (steps.has(node)) {
    speak(steps.get(node), say('editor.swap'))
    if (steps.get(node).parentElement) tighten(steps.get(node).parentElement)
  }
  save.hidden = circle.hidden = moment().phase === 'drawing' || isBroken(facts()) || !mark.shown || !mark.sheet
  speak(save, saved?.version === mark.version ? say('editor.saved') : say('desk.save'))
  speak(circle, say(`card.${CIRCLE}.name`))
  for (const button of [circle, ...sheets().map(({ node }) => given.get(node))]) if (button?.parentElement) tighten(button.parentElement)
}

standing((all, why) => {
  const now = said(), mark = outside()
  if (why === 'left') document.documentElement.removeAttribute('data-ul-values')
  if (why === 'left' || !mark || !document.documentElement.dataset.underlight) return show()
  if (now) {
    own(now.node, 'values', values, { head: true })
    own(now.node, 'enter', enter, { head: true })
    own(now.node, 'came', news, { head: true })
  }
  // A picture with a marked place belongs to its mark, so there another one begins on the page.
  for (const { node, role } of mark.settings?.mark ? [] : sheets()) if (role === 'given' && fileOf(node)) own(node, 'swap', swapOn(node), { head: true })
  for (const { node } of [...quietSteps(now), ...broughtHere(mark)]) own(node, canBring(node) ? 'pick' : 'enter', actOn(node), { head: true })
  const gives = sheets().find(({ role }) => role === 'gives')
  if (gives) {
    own(gives.node, 'save', save, { head: true })
    own(gives.node, 'circle', circle, { head: true })
  }
  show()
})
heed(show)
document.addEventListener('load', event => event.target.closest?.('.lg-node[data-ul-role=given]') && show(), true)
live.heed(tellNews)
follow(show)
