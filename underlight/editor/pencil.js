const TILE = 96

function noise(seed) {
  let s = seed
  return () => {
    s = (s + 0x6d2b79f5) | 0
    let t = Math.imul(s ^ (s >>> 15), 1 | s)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function pencil(color, grain = 0.55) {
  const c = document.createElement('canvas')
  c.width = c.height = TILE
  const g = c.getContext('2d')
  g.fillStyle = color
  g.fillRect(0, 0, TILE, TILE)
  const px = g.getImageData(0, 0, TILE, TILE), r = noise(7)
  for (let i = 3; i < px.data.length; i += 4) {
    const n = r() * 0.7 + r() * 0.3
    px.data[i] = 255 * (n < grain * 0.42 ? 0.28 + n : 0.8 + 0.2 * n)
  }
  g.putImageData(px, 0, 0)
  return g.createPattern(c, 'repeat')
}
