const random = seed => () => ((seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9E3779B9 | 0), ((seed ^ seed >>> 13) >>> 0) / 4294967296)

/** A line ruled with a pencil from one point to another, as the `d` of a filled path. Its roughness lies in the points:
 *  a filter would do the same and be worked out anew at every zoom. */
export function ruled([x0, y0], [x1, y1], { width = 2, shake = .7, seed = 1 } = {}) {
  const next = random(seed), long = Math.hypot(x1 - x0, y1 - y0) || 1, ux = (x1 - x0) / long, uy = (y1 - y0) / long
  const steps = Math.max(2, Math.round(long / 4)), bends = Array.from({ length: Math.ceil(long / 70) + 2 }, () => (next() - .5) * 2 * shake)
  const side = by => Array.from({ length: steps + 1 }, (_, step) => {
    const along = long * step / steps, at = along / 70, one = Math.floor(at), ease = (1 - Math.cos((at - one) * Math.PI)) / 2
    const off = bends[one] + (bends[one + 1] - bends[one]) * ease + by * (width / 2) * (step % steps ? .62 + next() * .62 : .5)
    return `${(x0 + ux * along - uy * off).toFixed(1)} ${(y0 + uy * along + ux * off).toFixed(1)}`
  })
  return `M${side(-1).join('L')}L${side(1).reverse().join('L')}Z`
}

const NS = 'http://www.w3.org/2000/svg'
const SIGNS = {
  tune: '<path d="M4 7h9"/><path d="M19 7h1"/><circle cx="16" cy="7" r="2.6"/><path d="M4 17h1"/><path d="M11 17h9"/><circle cx="8" cy="17" r="2.6"/>',
  inside: '<path d="m12.8 2.2a2 2 0 0 0-1.6 0L2.6 6.1a1 1 0 0 0 0 1.8l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 0-1.8z"/><path d="M2 12a1 1 0 0 0 .6.9l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 .6-.9"/><path d="M2 17a1 1 0 0 0 .6.9l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 .6-.9"/>',
  back: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  save: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/>',
  circle: '<path d="M8.6 4.4C4.8 5.6 2.6 8.8 3 12.4c.5 4.6 4.9 7.7 9.8 7.2 4.900-.5 8.6-4.3 8.2-8.700C20.6 6.500 16 3.800 11.3 4.300c-2 .2-3.700.9-4.900 1.900"/>',
  again: '<path d="M4 11a8 8 0 1 1 2.300 6.600"/><path d="M4 4.500V11h6.500"/>',
  folder: '<path d="M4 19V6a1.500 1.500 0 0 1 1.500-1.500h4l2.500 3h6.500A1.500 1.500 0 0 1 20 9v10a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/>',
}

document.body.insertAdjacentHTML('beforeend', `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="ul-lead" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency=".55" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="1.5"/></filter></svg>`)

export function h(name, given = {}, ...inside) {
  const element = Object.assign(document.createElement(name), given)
  element.append(...inside.filter(each => each !== null && each !== false))
  return element
}

export function sign(name) {
  const svg = document.createElementNS(NS, 'svg')
  for (const [key, value] of Object.entries({ viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': 1.9, 'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': true })) svg.setAttribute(key, value)
  svg.innerHTML = SIGNS[name]
  return svg
}


const smooth = points => points.map(([x, y], i) => {
  if (!i) return `M${x.toFixed(1)} ${y.toFixed(1)}`
  const before = points[i - 2] ?? points[i - 1], from = points[i - 1], after = points[i + 1] ?? [x, y]
  return 'C' + [from[0] + (x - before[0]) / 6, from[1] + (y - before[1]) / 6, x - (after[0] - from[0]) / 6, y - (after[1] - from[1]) / 6, x, y].map(value => value.toFixed(1)).join(' ')
}).join('')

/** A line around something `wide` and `high`, that ends a little beside where it began. */
export function ring(wide, high, seed) {
  const next = random(seed), points = [], turns = 13
  const bent = value => Math.sign(value) * Math.abs(value) ** .8
  for (let i = 0; i <= turns; i++) {
    const angle = -2.2 + i / 12 * Math.PI * 2, far = 1 + (i - 6) * .006 + (next() - .5) * .03
    points.push([wide / 2 + bent(Math.cos(angle)) * (wide / 2 - 1) * far, high / 2 + bent(Math.sin(angle)) * (high / 2 - 1) * far])
  }
  const svg = document.createElementNS(NS, 'svg')
  svg.setAttribute('class', 'ul-ring')
  svg.setAttribute('width', wide)
  svg.setAttribute('height', high)
  svg.setAttribute('aria-hidden', true)
  svg.innerHTML = `<path d="${smooth(points)}"/>`
  return svg
}
