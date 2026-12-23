import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { ask, language, say } from './hub.js'
import { shapes } from './choices.js'
import { quiet } from './head.js'
import { follow, moment } from './moment.js'
import { own } from './own.js'
import { h } from './signs.js'
import { heed, look, said } from './said.js'
import { beforeDrawing } from './live.js'
import { anotherSeed, facts, unchanged } from './sheet.js'
import { front, markOf, sheets, standing } from './table.js'
import { inStrip, tellStrip } from './pane.js'
import { wayOut } from './slip.js'
import { lack, line } from './trouble.js'
import { shield, slipField } from './words.js'

const STOP_AGAIN = 400, STOP_TRIES = 15

/** The one button. The rulers take it to their own foot while they stand. */
export const key = h('button', { type: 'button', className: 'ul-key', onclick: press })
const row = h('div', { className: 'ul-row' }, shapes, key)
export const foot = h('div', { className: 'ul-hand ul-foot' }, quiet, line, row)
shield(foot)

/** A card that needs no words, such as one for light, has its button on the sheet with its values. */
export const wordless = () => said() || !markOf(front()) || app.canvas.graph !== front() ? null : sheets().find(({ node, role }) => role === 'numbers' && node.subgraph)

/** The one next thing: what the button says and what it does. */
function next() {
  const now = said(), mark = markOf(front())
  if (mark && app.canvas.graph !== front()) {
    if (moment().phase === 'drawing' || starting) return { word: say('desk.stop'), act: stop }
    return { word: say(moment().phase === 'done' && unchanged() ? 'desk.again' : 'desk.draw'), draws: true, act: draw }
  }
  if (!now && !wordless()) return null
  if (moment().phase === 'drawing' || starting) return { word: say('desk.stop'), act: stop }
  if (!now) return { word: say('desk.draw'), draws: true, act: draw }
  const lacks = lack()
  if (lacks) return lacks.going ? { word: say('desk.stop'), going: true, share: lacks.share, act: lacks.stop } : { word: lacks.word, act: lacks.get }
  if (!now.prompt.trim()) return { word: say('desk.draw'), act: () => slipField.focus() }
  if (wayOut()) return wayOut()
  if (moment().phase !== 'done' || !facts() || now.prompt !== facts().words) return { word: say('desk.draw'), draws: true, act: draw }
  return unchanged() ? { word: say('desk.again'), draws: true, act: () => (anotherSeed(), draw()) } : { word: say('desk.draw_like_this'), draws: true, act: draw }
}

let stopping = false, run = 0
async function press() {
  const its = next()
  if (its && !(stopping && its.act === stop)) await its.act()
}

/** ComfyUI may take a second or two before it begins, and the button answers at once. */
let starting = false
async function draw() {
  run++
  starting = true
  show()
  try {
    await beforeDrawing()
    return await app.queuePrompt(0)
  } finally {
    starting = false
    show()
  }
}

let running = ''
api.addEventListener('execution_start', ({ detail }) => { running = detail?.prompt_id ?? '' })

/** The desk knows a run from the editor a moment after ComfyUI does, so it is asked until the drawing ends. Work of others in the queue is never touched. */
async function stop() {
  const sheet = markOf(front())?.sheet, mine = run
  stopping = true
  show()
  try {
    for (let tries = 0; tries < STOP_TRIES && mine === run && (moment().phase === 'drawing' || starting); tries++) {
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
  tellStrip()
  const its = next()
  if (!its) return
  // Without shapes the values stand where those would, so that the foot is one row.
  const beside = shapes.hidden ? row : foot
  if (quiet.parentElement !== beside) beside.prepend(quiet)
  if (!('ulKnobs' in document.documentElement.dataset) && key.parentElement !== row) row.append(key)
  if (key.textContent !== its.word) key.textContent = its.word
  key.lang = language()
  key.classList.toggle('ul-getting', Boolean(its.going))
  key.ariaBusy = stopping && its.act === stop
  key.style.setProperty('--ul-share', its.share ?? 0)
}

inStrip(next)
heed(show)
follow(show)
/** The rulers took the button along. When they are put away, it comes back. */
new MutationObserver(show).observe(document.documentElement, { attributes: true, attributeFilter: ['data-ul-knobs'] })

document.addEventListener('keydown', event => {
  if (event.key !== 'Enter' || !(event.ctrlKey || event.metaKey) || !event.target.closest?.('.ul-hand')) return
  event.preventDefault()
  event.stopImmediatePropagation()
  if (next()?.draws) press()
}, true)

standing((sheets, why) => {
  const now = said() ?? wordless()
  if (why === 'left' || !now || !document.documentElement.dataset.underlight) return
  if (!said()) quiet.hidden = line.hidden = true
  own(now.node, 'go', foot)
  look(true)
})
