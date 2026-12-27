import { app } from '/scripts/app.js'
import { languageOf } from '/underlight/fonts/speaks.js'
import { remember, say } from './hub.js'
import { follow } from './moment.js'
import { front, hostOf, markOf, sheets, standing } from './table.js'

const PANE = 1100, OPENED = 'Underlight.Bars'
const page = document.documentElement
document.head.appendChild(document.createElement('style')).textContent = `
:root[data-ul-folded] [data-testid=canvas-menu], :root[data-ul-folded] .pointer-events-auto:has(> [data-testid=zoom-controls-button]) { display: none !important; }
.ul-strip { position: fixed; z-index: 900; left: 16px; right: 60px; top: 6px; height: 30px; display: flex; justify-content: space-between; pointer-events: none; }
.ul-strip button { pointer-events: auto; height: 30px; padding: 0 14px; border: 0; border-radius: 4px; background: var(--ul-sheet, #333); color: var(--ul-ink, #eee); font: var(--type-word); cursor: pointer; }
.ul-strip button:focus-visible { outline: 2px solid var(--ul-you, #ffd84d); outline-offset: 2px; }
.ul-strip button:first-child { max-width: 60%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ul-strip .ul-said { font: var(--type-line); }
.ul-strip button:last-child { margin-left: auto; }
.ul-strip button[hidden] { display: none; }`

let folded = false, opened = sessionStorage.getItem(OPENED) === 'yes'

/** Beside a chat ComfyUI's own bars are away, in this page only. Its button at the top right brings them back, and then they stay. Returns whether this is such a window. */
export function fold() {
  const bars = app.extensionManager, beside = Boolean(markOf(front())) && innerWidth <= PANE
  if (folded && beside && !bars.focusMode) {
    remember(sessionStorage, OPENED, 'yes')
    folded = false
    opened = true
  }
  if (innerWidth > PANE) sessionStorage.removeItem(OPENED), opened = false
  const want = beside && !opened
  if (want !== folded) bars.focusMode = folded = want
  page.toggleAttribute('data-ul-pane', beside)
  page.toggleAttribute('data-ul-folded', folded)
  tellStrip()
  return beside
}

/** With the bars away nothing of ComfyUI's leads out of a sheet or starts it. */
const strip = Object.assign(document.createElement('div'), { className: 'ul-strip' })
strip.dataset.letters = ''
const back = document.createElement('button'), draw = document.createElement('button')
strip.append(back, draw)
back.addEventListener('click', () => app.canvas.setGraph(above()))
draw.addEventListener('click', () => step?.()?.act())
let phase = 'rest', step = null
/** Inside a sheet the one button hangs here. `next` says what it does now: `{ word, act }`. */
export const inStrip = next => { step = next }

/** The level one came from. */
const above = () => hostOf(app.canvas.graph)?.graph ?? front()

const nameOfFile = () => (app.extensionManager.workflow?.activeWorkflow?.filename ?? '').replace(` ${markOf(front()).sheet}`, '')

export function tellStrip() {
  if (!folded) return strip.remove()
  const { graph } = app.canvas, inside = graph !== front()
  back.hidden = !inside
  if (inside) {
    const part = above().name
    back.textContent = `← ${part ?? nameOfFile()}`
    back.lang = languageOf(back.textContent)
    back.classList.toggle('ul-said', part === undefined)
  }
  draw.hidden = !inside && sheets().some(({ node }) => node.widgets?.some(({ name, type }) => type === 'underlight' && name === 'go'))
  const word = step?.()?.word ?? say('desk.draw')
  if (draw.textContent !== word) draw.textContent = word
  if (!strip.isConnected) document.body.append(strip)
}

follow(now => {
  if (now.phase === phase) return
  phase = now.phase
  tellStrip()
})
standing(() => fold())
