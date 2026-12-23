import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { ask, say } from './hub.js'
import { shapes } from './choices.js'
import { follow, moment } from './moment.js'
import { own } from './own.js'
import { h } from './pencil.js'
import { heed, look, said } from './said.js'
import { facts, unchanged } from './sheet.js'
import { standing } from './table.js'
import { lack, line } from './trouble.js'
import { shield, slipField } from './words.js'

const STOP_AGAIN = 400, STOP_TRIES = 15

const key = h('button', { type: 'button', className: 'ul-key', onclick: press })
const foot = h('div', { className: 'ul-hand ul-foot' }, line, h('div', { className: 'ul-row' }, shapes, key))
shield(foot)

/** The one next thing: what the button says and what it does. */
function next() {
  const now = said()
  if (!now) return null
  if (moment().phase === 'drawing') return { word: 'stop', act: stop }
  const lacks = lack()
  if (lacks) return lacks.busy ? { word: 'stop', getting: true, share: lacks.share, act: lacks.stop } : { word: 'get', facts: { size: lacks.size }, act: lacks.get }
  if (!now.prompt.trim()) return { word: 'draw', act: () => slipField.focus() }
  if (moment().phase !== 'done' || !facts() || now.prompt !== facts().words) return { word: 'draw', act: draw }
  return { word: unchanged() ? 'another' : 'like_this', act: draw }
}

let stopping = false, run = 0
async function press() {
  const its = next()
  if (its && !(stopping && its.act === stop)) await its.act()
}

const draw = () => { run++; return app.queuePrompt(0) }

let running = ''
api.addEventListener('execution_start', ({ detail }) => { running = detail?.prompt_id ?? '' })

/** The desk knows a run from the editor a moment after ComfyUI does, so it is asked until the drawing ends. Work of others in the queue is never touched. */
async function stop() {
  const sheet = said()?.mark.sheet, mine = run
  stopping = true
  show()
  try {
    for (let tries = 0; tries < STOP_TRIES && mine === run && moment().phase === 'drawing'; tries++) {
      if (sheet) await ask('stop', { id: sheet })
      else if (running) await api.interrupt(running)
      await new Promise(done => setTimeout(done, STOP_AGAIN))
    }
  } catch (error) {
    console.error('Underlight', error)
  } finally {
    stopping = false
    show()
  }
}

function show() {
  const its = next()
  if (!its) return
  const text = say(`editor.go.${its.word}`, its.facts)
  if (key.textContent !== text) key.textContent = text
  key.classList.toggle('ul-getting', Boolean(its.getting))
  key.ariaBusy = stopping && its.act === stop
  key.style.setProperty('--ul-share', its.share ?? 0)
}

heed(show)
follow(show)

document.addEventListener('keydown', event => {
  if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey) || !event.target.closest?.('.ul-hand')) return
  event.preventDefault()
  event.stopImmediatePropagation()
  if (!['stop', 'get'].includes(next()?.word)) press()
}, true)

standing((sheets, why) => {
  const now = said()
  if (why === 'left' || !now || !document.documentElement.dataset.underlight) return
  own(now.node, 'ul_go', foot)
  look(true)
})
