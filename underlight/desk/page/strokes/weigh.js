/** The rule of `trace/weigh.py`, for the browser. `map` holds three bytes for every pixel: how far it lies inside the edge of its line, half the width of that line, and how dark it is. */
export const FINE = 8, WIDE = 12, ZERO = 128

export function weighed(map, { weight, reach, thinnest }, ink = [26, 26, 31], out = new Uint8ClampedArray(map.length)) {
  const grow = new Float32Array(256), by = reach ** (2 * weight - 1)
  for (let byte = 0; byte < 256; byte++) {
    const half = byte / WIDE
    grow[byte] = .5 + Math.max(half * by, Math.min(half, thinnest)) - half - ZERO / FINE
  }
  for (let at = 0; at < map.length; at += 4) {
    const cover = Math.min(1, Math.max(0, map[at] / FINE + grow[map[at + 1]])) * map[at + 2]
    out[at] = ink[0]
    out[at + 1] = ink[1]
    out[at + 2] = ink[2]
    out[at + 3] = cover
  }
  return out
}
