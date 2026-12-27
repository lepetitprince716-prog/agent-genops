/** Turns are nine numbers, row by row. Places are three. */
const RAD = Math.PI / 180

export const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
export const less = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
export const times = (a, by) => [a[0] * by, a[1] * by, a[2] * by]
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
export const long = a => Math.hypot(a[0], a[1], a[2])
export const unit = a => times(a, 1 / (long(a) || 1))
export const clamp = (value, low, high) => Math.min(high, Math.max(low, value))
export const round = (value, digits = 3) => Math.round(value * 10 ** digits) / 10 ** digits || 0

export function about(axis, degrees) {
  const c = Math.cos(degrees * RAD), s = Math.sin(degrees * RAD)
  return axis === 0 ? [1, 0, 0, 0, c, -s, 0, s, c] : axis === 1 ? [c, 0, s, 0, 1, 0, -s, 0, c] : [c, -s, 0, s, c, 0, 0, 0, 1]
}

export function join(...turns) {
  return turns.reduce((a, b) => {
    const out = new Array(9)
    for (let row = 0; row < 3; row++) for (let column = 0; column < 3; column++) out[row * 3 + column] = a[row * 3] * b[column] + a[row * 3 + 1] * b[column + 3] + a[row * 3 + 2] * b[column + 6]
    return out
  })
}

export const back = m => [m[0], m[3], m[6], m[1], m[4], m[7], m[2], m[5], m[8]]
export const turn = (m, v) => [m[0] * v[0] + m[1] * v[1] + m[2] * v[2], m[3] * v[0] + m[4] * v[1] + m[5] * v[2], m[6] * v[0] + m[7] * v[1] + m[8] * v[2]]
export const column = (m, n) => [m[n], m[n + 3], m[n + 6]]
export const columns = (x, y, z) => [x[0], y[0], z[0], x[1], y[1], z[1], x[2], y[2], z[2]]
export const degrees = radians => radians / RAD
export const radians = degrees => degrees * RAD
export const around = turned => 180 - ((180 - turned) % 360 + 360) % 360
