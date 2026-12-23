import { $, fill, h } from './dom.js'
import { say, spoken } from './server.js'
import { desk, drawnFromWords, model, show, top, view } from './state.js'
import { answered, copyLetter, draw, forget } from './actions.js'
import { openDrawer } from './drawer.js'
import { controls } from './controls.js'
import { added, groups, thumbs } from './others.js'

const form = $('work')
const words = h('textarea', { id: 'words', name: 'idea', rows: 2, oninput: event => { desk.words = event.target.value; desk.unsent = true; fit(); show() }, onkeydown: event => {
  if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); draw() }
} })
const label = h('label', { for: 'words' })
const slip = h('div', { class: 'slip' }, words)
const came = h('div', { class: 'came' })
const settings = h('div', { class: 'settings' })
const doing = h('div', { class: 'doing' })
const byAi = h('div', { class: 'by-ai' })
form.append(label, slip, came, settings, h('div', { class: 'send' }, doing, byAi))
form.onsubmit = event => { event.preventDefault(); draw() }

/** Firefox has no `field-sizing`. */
function fit() {
  if (CSS.supports('field-sizing', 'content')) return
  words.style.height = 'auto'
  words.style.height = `${words.scrollHeight}px`
}

view(() => {
  form.hidden = desk.firstStart || !desk.opened
  document.body.classList.toggle('empty', !desk.sheet && !desk.firstStart)
  if (form.hidden) return
  label.textContent = say('desk.title.words')
  if (words.value !== desk.words) { words.value = desk.words; fit() }
  const version = top()
  const begun = drawnFromWords(version)
  const [group, before] = [version, begun].map(wanted => wanted ? groups(desk.sheet.versions).find(found => found.includes(wanted)) : [])
  const laid = fill(came, [spoken(), desk.sheet?.id, desk.depth, version, [...before, ...group].map(other => [other.id, other.picture])], () => version && [
    version !== begun && [thumbs(desk.sheet, before), version.idea && h('p', { class: 'said' }, h('span', {}, version.idea))],
    added(version),
    desk.depth === 'more' && version.prompt !== version.idea && h('p', { class: 'read' }, version.prompt),
    group.length > 1 && thumbs(desk.sheet, group)
  ])
  if (laid) came.querySelector('.thumbs .now')?.scrollIntoView({ block: 'nearest' })
  fill(settings, [spoken(), desk.card?.id, desk.touched, desk.model, model(), version?.id, desk.cards.length], () => controls(begun))
  settings.hidden = doing.hidden = desk.letterOut
  const arriving = Object.values(desk.tasks).some(task => task.state === 'running')
  const waits = arriving && desk.waiting && desk.waiting.given.sheet === (desk.sheet?.id ?? '') && !desk.unsent
  const time = timeOf(begun)
  fill(doing, [spoken(), desk.sending, !desk.words.trim(), Boolean(waits), time], () => waits ? [
    h('p', { class: 'waits' }, say('desk.when_ready')), h('button', { type: 'button', onclick: forget }, say('desk.never_mind'))
  ] : [
    h('button', { class: 'main', disabled: !desk.words.trim() || Boolean(desk.sending) }, say('desk.draw')),
    time && h('p', { class: 'takes' }, time)
  ])
  fill(byAi, [spoken(), desk.letterOut, desk.letterOut && desk.letterText, !desk.words.trim(), desk.offers.has('list_ai')], () => desk.letterOut ? answerPlace() : [
    h('button', { type: 'button', disabled: !desk.words.trim(), onclick: () => copyLetter() }, say('desk.copy')),
    desk.offers.has('list_ai') && h('button', { type: 'button', onclick: () => openDrawer('ai') }, say('desk.title.ai'))
  ])
})

/** Nothing is said about a graphics card that never ran it. */
function timeOf(version) {
  const chosen = desk.card.models.find(other => other.id === model())
  const pace = desk.touched.pace ?? (version?.card === desk.card.id ? version.settings.pace : '')
  const { seconds, time } = (pace === 'quick' && chosen?.quick) || chosen || {}
  return seconds ? time : ''
}

function answerPlace() {
  const answer = h('textarea', { id: 'answer', rows: 4, oninput: () => { go.disabled = !answer.value.trim() } })
  const go = h('button', { type: 'button', class: 'main', disabled: true, onclick: () => answered(answer.value) }, say('desk.draw'))
  return [
    h('label', { for: 'letter' }, say(desk.letterText ? 'desk.copy.by_hand' : 'desk.copied')),
    desk.letterText && h('textarea', { id: 'letter', readOnly: true, rows: 4, onfocus: event => event.target.select() }, desk.letterText),
    h('label', { for: 'answer' }, say('desk.answer')),
    answer,
    h('div', { class: 'doing' }, go, h('button', { type: 'button', onclick: () => { desk.letterOut = false; show() } }, say('desk.never_mind')))
  ]
}
