/** What is drawn by hand: the lead of a pencil, the wax of a running line. */
const random = seed => () => ((seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9E3779B9 | 0), ((seed ^ seed >>> 13) >>> 0) / 4294967296)

const smooth = points => points.map((point, place) => {
  if (!place) return `M${point[0].toFixed(1)} ${point[1].toFixed(1)}`
  const before = points[place - 2] ?? points[place - 1], from = points[place - 1], next = points[place + 1] ?? point
  return `C${[from[0] + (point[0] - before[0]) / 6, from[1] + (point[1] - before[1]) / 6, point[0] - (next[0] - from[0]) / 6, point[1] - (next[1] - from[1]) / 6, ...point].map(value => value.toFixed(1)).join(' ')}`
}).join('')

export function stroke(from, to, level, seed, shake = 1) {
  const chance = random(seed), parts = Math.max(3, Math.round(Math.abs(to - from) / 70))
  return smooth(Array.from({ length: parts + 1 }, (_, part) => [from + (to - from) * part / parts, level + (part % parts ? (chance() - .5) * 2 * shake : 0)]))
}

const upright = path => path.replace(/(-?[\d.]+) (-?[\d.]+)/g, '$2 $1')

function around(width, height, seed) {
  const chance = random(seed), turn = value => Math.sign(value) * Math.abs(value) ** .8
  return smooth(Array.from({ length: 14 }, (_, part) => {
    const angle = -2.2 + part / 12 * Math.PI * 2, wide = 1 + (part - 6) * .006 + (chance() - .5) * .03
    return [width / 2 + turn(Math.cos(angle)) * (width / 2 - 1) * wide, height / 2 + turn(Math.sin(angle)) * (height / 2 - 1) * wide]
  }))
}

const lead = (path, more = '') => `<path fill="none" stroke-linecap="round" filter="url(#lead)" d="${path}" ${more}/>`

const DRAWN = {
  lead: (width, height) => lead(stroke(0, width, height / 2, 29, .8)),
  ring: (width, height, seed) => `<path d="${around(width, height, seed)}"/>`,
  run: width => `<path d="${stroke(5, width - 5, 6, 21, .9)}" fill="none" stroke="var(--run)" stroke-width="9" stroke-linecap="round" filter="url(#wax)"/>`,
  frame: (width, height) => [
    stroke(-9, width + 7, 0, 41, .7), stroke(-6, width + 9, height, 43, .7), upright(stroke(-7, height + 9, 0, 47, .7)), upright(stroke(-9, height + 6, width, 53, .7)),
    upright(stroke(-10, 14, width / 2, 5, .7)), upright(stroke(height - 14, height + 10, width / 2, 6, .7)), stroke(-10, 14, height / 2, 7, 0), stroke(width - 14, width + 10, height / 2, 8, 0)
  ].map(path => lead(path, 'stroke="var(--draw-line)" stroke-width="2"')).join(''),
  way(width, height, seed, rows, place) {
    const at = [...place.querySelectorAll('.thumb')].map(({ offsetLeft: left, offsetTop: top, offsetWidth: size }) => ({ left, top, across: left + size / 2, down: top + size / 2, end: top + size }))
    return lead(rows.map(([from, off], row) => {
      const [here, before] = [at[row], at[from]]
      if (!before) return ''
      return off && !rows[from][1] ? `M${before.across} ${before.end}V${here.down - 14}Q${before.across} ${here.down} ${before.across + 12} ${here.down}H${here.left}` : `M${before.across} ${before.end}V${here.top}`
    }).join(''), 'stroke="var(--mark)" stroke-width="2.4"')
  },
  ruler(width, height, seed, { low, high, now, tested, ticks }) {
    const at = value => (value - low) / (high - low) * width, tall = ticks % 5 ? 4 : 5
    const marks = Array.from({ length: ticks + 1 }, (_, tick) => `<path d="M${(tick / ticks * width).toFixed(1)} ${tick % tall ? 11 : 6}V17" stroke="var(--tick)" stroke-width="1.6"/>`).join('')
    const line = (to, colour, thick) => lead(stroke(1, Math.max(to, 2), 17, 5 + Math.round(width), .8), `stroke="var(--${colour})" stroke-width="${thick}"`)
    return `${marks}${line(width - 1, 'tick', 1.6)}${line(at(now), 'mark', 4)}<circle cx="${at(tested)}" cy="17" r="5" fill="var(--leaf)" stroke="var(--mark)" stroke-width="2.2"/><path transform="translate(${at(now)})" d="M0 -1L.6 24" stroke="var(--mark)" stroke-width="4.5" stroke-linecap="round" filter="url(#lead)"/>`
  }
}

const known = new WeakMap(), grown = new ResizeObserver(() => drawPens())

/** An element with `data-pen` is drawn over, again only when its size or its facts change. `data-facts` is JSON for the pen that needs more than a size. */
export function drawPens() {
  let seed = 11
  for (const place of document.querySelectorAll('[data-pen]')) {
    const { pen, facts = '{}' } = place.dataset, width = place.offsetWidth, height = place.offsetHeight, key = `${pen} ${width} ${height} ${facts}`
    seed += 17
    if (!known.has(place)) { known.set(place, ''); grown.observe(place) }
    if (!width || known.get(place) === key) continue
    known.set(place, key)
    place.querySelector(':scope > svg.pen')?.remove()
    place.insertAdjacentHTML('afterbegin', `<svg class="pen ${pen}-line" aria-hidden="true">${DRAWN[pen](width, height, seed, JSON.parse(facts), place)}</svg>`)
  }
}

document.body.insertAdjacentHTML('afterbegin', `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>
<filter id="lead" filterUnits="userSpaceOnUse" x="-20" y="-20" width="2600" height="1600"><feTurbulence type="fractalNoise" baseFrequency=".55" numOctaves="2" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="1.5"/></filter>
<filter id="wax" filterUnits="userSpaceOnUse" x="-20" y="-20" width="2600" height="1600"><feTurbulence type="fractalNoise" baseFrequency=".5" numOctaves="2" seed="9" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="2.2" result="d"/><feColorMatrix in="n" values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 -5 0 0 0 4.5" result="g"/><feComposite in="d" in2="g" operator="in"/></filter></defs></svg>`)
