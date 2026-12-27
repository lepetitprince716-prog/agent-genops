import { app } from '/scripts/app.js'
import { foot, key } from './go.js'
import { front, standing } from './table.js'

document.head.appendChild(document.createElement('style')).textContent = `
[data-ul-raised] { position: relative; z-index: 3; translate: 0 calc(var(--ul-raise) * -1px); }
[data-ul-raised]::before { content: ''; position: absolute; z-index: -1; inset: -20px calc(var(--ul-right) * -1px) -16px calc(var(--ul-left) * -1px); background: linear-gradient(transparent, var(--ul-paper) 20px); }`

const EDGE = 12
/** How far down this sheet is seen: to the edge of the window, or to ComfyUI's own bar where that lies over it. */
function seenTo(paper) {
  const bar = document.querySelector('[data-testid=zoom-controls-button]')?.parentElement, its = bar?.checkVisibility() && bar.getBoundingClientRect()
  return (its && its.left < paper.right && its.right > paper.left && its.top > innerHeight / 2 ? its.top : innerHeight) - EDGE
}

/** The sheet the button stands on. The table may stay where it is while the sheet is laid higher. */
let followed = null
let row = null
const lower = () => { row?.removeAttribute('data-ul-raised'); row = null }

/** In a low window the row with the one button comes up over the rulers, as far as it has to and no further than the first of them. */
function raise() {
  const now = key.isConnected && app.canvas.graph === front() ? key.parentElement : null, sheet = now?.closest('.lg-node')
  if (row !== now) lower()
  if (!sheet) return
  if (sheet !== followed) moved.observe(followed = sheet, { attributes: true, attributeFilter: ['style'] })
  const { scale } = app.canvas.ds, by = Number(now.hasAttribute('data-ul-raised') && now.style.getPropertyValue('--ul-raise')) || 0
  const lies = now.getBoundingClientRect(), all = foot.getBoundingClientRect(), paper = sheet.getBoundingClientRect()
  const over = Math.round(Math.min((lies.bottom - seenTo(paper)) / scale + by, (lies.top - all.top) / scale + by))
  if (over <= 0) return lower()
  row = now
  for (const [name, value] of [['raise', over], ['left', (lies.left - paper.left) / scale], ['right', (paper.right - lies.right) / scale]]) now.style.setProperty(`--ul-${name}`, value)
  now.setAttribute('data-ul-raised', '')
}

let due = 0
const soon = () => { due ||= requestAnimationFrame(() => { due = 0; raise() }) }
const moved = new MutationObserver(soon), sized = new ResizeObserver(soon)
addEventListener('resize', soon)
standing((sheets, why) => {
  moved.disconnect()
  sized.disconnect()
  followed = null
  if (why === 'left') return lower()
  const pane = document.querySelector('[data-testid=transform-pane]')
  if (pane) moved.observe(pane, { attributes: true, attributeFilter: ['style'] })
  moved.observe(foot, { childList: true, subtree: true })
  sized.observe(foot)
  soon()
})
