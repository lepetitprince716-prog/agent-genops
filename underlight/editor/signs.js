// Signs and lines as a pencil draws them. No file is fetched for them.
import { random } from './pencil.js'

const NS = 'http://www.w3.org/2000/svg'
const SIGNS = {
  tune: '<path d="M4 7h9"/><path d="M19 7h1"/><circle cx="16" cy="7" r="2.6"/><path d="M4 17h1"/><path d="M11 17h9"/><circle cx="8" cy="17" r="2.6"/>',
  inside: '<path d="m12.8 2.2a2 2 0 0 0-1.6 0L2.6 6.1a1 1 0 0 0 0 1.8l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 0-1.8z"/><path d="M2 12a1 1 0 0 0 .6.9l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 .6-.9"/><path d="M2 17a1 1 0 0 0 .6.9l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 .6-.9"/>',
  back: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  save: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/>',
  circle: '<path d="M8.6 4.4C4.8 5.6 2.6 8.8 3 12.4c.5 4.6 4.9 7.7 9.8 7.2 4.900-.5 8.6-4.3 8.2-8.700C20.6 6.500 16 3.800 11.3 4.300c-2 .2-3.700.9-4.900 1.900"/>',
  again: '<path d="M4 11a8 8 0 1 1 2.300 6.600"/><path d="M4 4.500V11h6.500"/>',
  swap: '<path d="M4 8h14"/><path d="m14 4 4 4-4 4"/><path d="M20 16H6"/><path d="m10 12-4 4 4 4"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="1.5"/><path d="m4 17 5-5.5 4 4 2.5-2.5 5 5"/><circle cx="15.5" cy="9" r="1.5"/>',
  folder: '<path d="M4 19V6a1.500 1.500 0 0 1 1.500-1.500h4l2.500 3h6.500A1.500 1.500 0 0 1 20 9v10a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/>',
}

document.body.insertAdjacentHTML('beforeend', `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="ul-lead" x="-10%" y="-10%" width="120%" height="120%"><feTurbulence type="fractalNoise" baseFrequency=".55" numOctaves="2" seed="4"/><feDisplacementMap in="SourceGraphic" scale="1.5"/></filter>
<filter id="ul-circled" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB"><feComponentTransfer in="SourceAlpha" result="hole"><feFuncA type="table" tableValues="1 0"/></feComponentTransfer>
<feMorphology in="hole" operator="dilate" radius="4.5" result="far"/><feMorphology in="hole" operator="dilate" radius="3.5" result="near"/>
<feFlood flood-color="#17242A" flood-opacity=".55"/><feComposite in2="far" operator="in" result="edge"/><feFlood flood-color="#FFD84A"/><feComposite in2="near" operator="in" result="line"/>
<feMerge x="3%" y="3%" width="94%" height="94%" result="round"><feMergeNode in="edge"/><feMergeNode in="line"/></feMerge><feComposite in="round" in2="hole" operator="out" result="round"/><feMerge><feMergeNode in="SourceGraphic"/><feMergeNode in="round"/></feMerge></filter></svg>`)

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

/** A choice has no size before its sheet is seen, and another one in each language, so its ring is drawn whenever that changes. */
const sized = new ResizeObserver(all => all.forEach(({ target }) => {
  target.querySelector(':scope > .ul-ring')?.remove()
  if (target.offsetWidth) target.prepend(ring(target.offsetWidth, target.offsetHeight, Number(target.dataset.ulRing)))
}))
export function ringed(element, seed) {
  element.dataset.ulRing = seed
  sized.observe(element)
  return element
}

/** A line around something `wide` and `high`, that ends a little beside where it began. */
function ring(wide, high, seed) {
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
