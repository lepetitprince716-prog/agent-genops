/** The same shapes as `stage/shapes.py`. Change both. */
const STEP = 0.18, ROUND = 32

export function boxes(shape, [wide, high, deep], window) {
  if (shape === 'table') {
    const top = Math.min(0.05, high / 4), leg = Math.min(0.07, wide / 6, deep / 6), x = wide / 2 - leg, z = deep / 2 - leg
    return [[0, high - top, 0, wide, top, deep], ...[-1, 1].flatMap(a => [-1, 1].map(b => [a * x, 0, b * z, leg, high - top, leg]))]
  }
  if (shape === 'stairs') {
    const count = stepsOf(high)
    return Array.from({ length: count }, (_, n) => [0, 0, deep / 2 - deep * (n + 0.5) / count, wide, high * (n + 1) / count, deep / count])
  }
  if (shape === 'wall' && window) {
    const open = Math.min(window[0], wide - 0.1), tall = Math.min(window[1], high - 0.05), sill = Math.min(window[2], high - 0.1)
    const over = Math.max(high - sill - tall, 0), side = (wide - open) / 2
    return [[-(wide - side) / 2, 0, 0, side, high, deep], [(wide - side) / 2, 0, 0, side, high, deep], [0, 0, 0, open, sill, deep], [0, high - over, 0, open, over, deep]].filter(box => box[3] > 0.001 && box[4] > 0.001)
  }
  return [[0, 0, 0, wide, high, deep]]
}

export const stepsOf = high => Math.max(2, roundEven(high / STEP))
/** Python rounds a half to the even number, and the stairs must have as many steps in both. */
const roundEven = value => Math.abs(value % 1) === 0.5 ? 2 * Math.round(value / 2) : Math.round(value)

export function topAt(shape, [, high, deep], z) {
  if (shape !== 'stairs') return high
  const count = stepsOf(high)
  return high * (Math.min(Math.max(Math.trunc((deep / 2 - z) / deep * count), 0), count - 1) + 1) / count
}

const CORNERS = [[-0.5, 0, -0.5], [0.5, 0, -0.5], [0.5, 0, 0.5], [-0.5, 0, 0.5], [-0.5, 1, -0.5], [0.5, 1, -0.5], [0.5, 1, 0.5], [-0.5, 1, 0.5]]
const SIDES = [[3, 2, 6, 7], [1, 0, 4, 5], [2, 1, 5, 6], [0, 3, 7, 4], [7, 6, 5, 4], [0, 1, 2, 3]]
const LOOKS = [[0, 0, 1], [0, 0, -1], [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0]]

/** Points, faces, and where each point looks. */
export function skin(shape, size, window) {
  if (shape === 'ball') return rounded(size, Array.from({ length: ROUND / 2 + 1 }, (_, n) => [Math.sin(n * 2 * Math.PI / ROUND) * size[0] / 2, size[1] / 2 - Math.cos(n * 2 * Math.PI / ROUND) * size[1] / 2]), true)
  if (shape === 'cylinder') { const r = size[0] / 2, high = size[1]; return rounded(size, [[0, 0], [r, 0], [r, 0], [r, high], [r, high], [0, high]], false) }
  const points = [], looks = [], faces = []
  for (const [x, y, z, wide, high, deep] of boxes(shape, size, window)) {
    SIDES.forEach((corners, side) => {
      const at = points.length / 3
      for (const corner of corners) { points.push(CORNERS[corner][0] * wide + x, CORNERS[corner][1] * high + y, CORNERS[corner][2] * deep + z); looks.push(...LOOKS[side]) }
      faces.push(at, at + 1, at + 2, at, at + 2, at + 3)
    })
  }
  return { points: new Float32Array(points), looks: new Float32Array(looks), faces: new Uint16Array(faces) }
}

function rounded([wide, high, deep], outline, smooth) {
  const points = [], looks = [], faces = [], flat = deep / wide
  outline.forEach(([r, y], ring) => {
    for (let k = 0; k < ROUND; k++) {
      const c = Math.cos(k * 2 * Math.PI / ROUND), s = Math.sin(k * 2 * Math.PI / ROUND)
      points.push(c * r, y, s * r * flat)
      const look = smooth ? [c * r / (wide / 2) ** 2, (y - high / 2) / (high / 2) ** 2, s * r * flat / (deep / 2) ** 2] : ring < 2 ? [0, -1, 0] : ring < 4 ? [c * flat, 0, s] : [0, 1, 0]
      const by = 1 / (Math.hypot(...look) || 1)
      looks.push(look[0] * by, look[1] * by, look[2] * by)
      if (ring < outline.length - 1) { const here = ring * ROUND + k, beside = ring * ROUND + (k + 1) % ROUND; faces.push(here, here + ROUND, beside, beside, here + ROUND, beside + ROUND) }
    }
  })
  return { points: new Float32Array(points), looks: new Float32Array(looks), faces: new Uint16Array(faces) }
}
