const random = seed => () => ((seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9E3779B9 | 0), ((seed ^ seed >>> 13) >>> 0) / 4294967296)

/** A pencil line from left to right (or down, `upright`) as the `d` of a filled path. Its roughness lies in the points, because a filter is worked out anew at every zoom of ComfyUI's table. */
export function ruled(from, to, level, { width = 2, shake = .7, seed = 1, upright = false } = {}) {
  const next = random(seed), long = Math.max(1, to - from), steps = Math.max(2, Math.round(long / 4)), bends = Array.from({ length: Math.ceil(long / 70) + 2 }, () => (next() - .5) * 2 * shake)
  const side = by => Array.from({ length: steps + 1 }, (_, step) => {
    const along = long * step / steps, at = along / 70, one = Math.floor(at), ease = (1 - Math.cos((at - one) * Math.PI)) / 2
    return [from + along, level + bends[one] + (bends[one + 1] - bends[one]) * ease + by * width / 2 * (step % steps ? .92 + next() * .16 : 1)]
  })
  const [over, below] = [side(-1), side(1).reverse()], round = ([x, y], way) => [-.5, 0, .5].map(turn => [x + way * width / 2 * Math.cos(turn * Math.PI / 2), y + way * width / 2 * (1 + Math.sin(turn * Math.PI / 2))])
  return `M${[...over, ...round(over.at(-1), 1), ...below, ...round(below.at(-1), -1)].map(point => (upright ? [...point].reverse() : point).map(value => value.toFixed(1)).join(' ')).join('L')}Z`
}

/** A circle around a choice, drawn by hand. */
export function ringed(width, height, seed) {
  const next = random(seed), turn = value => Math.sign(value) * Math.abs(value) ** .8
  const points = Array.from({ length: 14 }, (_, part) => {
    const angle = -2.2 + part / 12 * Math.PI * 2, wide = 1 + (part - 6) * .006 + (next() - .5) * .03
    return [width / 2 + turn(Math.cos(angle)) * (width / 2 - 1) * wide, height / 2 + turn(Math.sin(angle)) * (height / 2 - 1) * wide]
  })
  return points.map((point, place) => {
    if (!place) return `M${point.map(value => value.toFixed(1)).join(' ')}`
    const before = points[place - 2] ?? points[place - 1], from = points[place - 1], after = points[place + 1] ?? point
    return `C${[from[0] + (point[0] - before[0]) / 6, from[1] + (point[1] - before[1]) / 6, point[0] - (after[0] - from[0]) / 6, point[1] - (after[1] - from[1]) / 6, ...point].map(value => value.toFixed(1)).join(' ')}`
  }).join('')
}

export const drawn = (inside, kind = '') => {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  svg.setAttribute('aria-hidden', 'true')
  if (kind) svg.setAttribute('class', kind)
  svg.innerHTML = inside
  return svg
}

const SIGNS = {
  more: '<path d="m7 10 5 5 5-5"/>',
  back: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  plus: '<path d="M6 12h12"/><path d="M12 6v12"/>',
  less: '<path d="M6 12h12"/>',
  on: '<path d="m5 12.500 4.500 4.500L19 7.500"/>'
}
export const sign = name => {
  const svg = drawn(SIGNS[name], 'knob-sign')
  svg.setAttribute('viewBox', '0 0 24 24')
  return svg
}
