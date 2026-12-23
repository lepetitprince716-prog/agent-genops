export const random = seed => () => ((seed = Math.imul(seed ^ seed >>> 15, 2246822519) + 0x9E3779B9 | 0), ((seed ^ seed >>> 13) >>> 0) / 4294967296)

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
