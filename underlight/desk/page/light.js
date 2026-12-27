const lamp = document.createElement('div')
lamp.className = 'lamp'
let due = 0, watched = new Set()

const within = (value, low, high) => Math.min(high, Math.max(low, value))

/** One lamp for the whole table. It lies under the sheet or the card with `data-lamp`, 0 to 1, shines out round it and lights the near edges of the other sheets. */
function shine() {
  const sheets = [...document.querySelectorAll('.sheet')].filter(sheet => sheet.getClientRects().length)
  const lit = [...document.querySelectorAll('[data-lamp]')].filter(sheet => sheet.getClientRects().length).at(-1)
  const power = lit ? Number(lit.dataset.lamp) : 0
  if (!lit) return void lamp.style.setProperty('--glow-by', String(power))
  const place = lit.closest('#table') ?? document.body
  const about = place.getBoundingClientRect()
  // all are measured before anything is written, or each of them would have the whole page worked out anew
  const boxes = new Map(sheets.map(sheet => [sheet, sheet.getBoundingClientRect()]))
  const at = lit.getBoundingClientRect(), across = at.left + at.width / 2, down = at.top + at.height / 2
  if (lamp.parentElement !== place) place.prepend(lamp)
  lamp.style.setProperty('--glow-by', String(power))
  Object.assign(lamp.style, { left: `${at.left - about.left}px`, top: `${at.top - about.top}px`, width: `${at.width}px`, height: `${at.height}px` })
  document.body.style.setProperty('--lamp-x', `${across}px`)
  document.body.style.setProperty('--lamp-y', `${down}px`)
  lit.style.setProperty('--power', String(power))
  for (const sheet of sheets) {
    const box = boxes.get(sheet), set = (name, value) => sheet.style.setProperty(name, value)
    const beside = Math.max(at.left - box.right, box.left - at.right, 0), below = Math.max(at.top - box.bottom, box.top - at.bottom, 0)
    const right = box.left + box.width / 2 - across, under = box.top + box.height / 2 - down, long = Math.hypot(right, under) || 1
    set('--dx', (right / long).toFixed(3))
    set('--dy', (under / long).toFixed(3))
    set('--nx', `${within(across, box.left, box.right) - box.left}px`)
    set('--ny', `${within(down, box.top, box.bottom) - box.top}px`)
    set('--fw', beside >= below ? '340px' : '620px')
    set('--fh', beside >= below ? '620px' : '340px')
    set('--by', (power * within(1 - Math.hypot(beside, below) / 640, 0, 1)).toFixed(3))
  }
}

const seen = new ResizeObserver(() => relight())

/** After anything moved. What is measured is measured once, before the next picture of the page. */
export function relight() {
  due ||= requestAnimationFrame(() => {
    due = 0
    for (const sheet of document.querySelectorAll('.sheet')) if (!watched.has(sheet)) { watched.add(sheet); seen.observe(sheet) }
    for (const sheet of watched) if (!sheet.isConnected) { watched.delete(sheet); seen.unobserve(sheet) }
    shine()
  })
}
addEventListener('resize', relight)
addEventListener('scroll', relight, true)
