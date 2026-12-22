import { contrast, hex, rgbToLab } from './oklab.js'

const SIDE = 96, GROUPS = 9

function pixels(img) {
  const c = document.createElement('canvas')
  c.width = c.height = SIDE
  const g = c.getContext('2d')
  g.drawImage(img, 0, 0, SIDE, SIDE)
  const d = g.getImageData(0, 0, SIDE, SIDE).data
  return Array.from({ length: SIDE * SIDE }, (_, i) => rgbToLab([d[4 * i], d[4 * i + 1], d[4 * i + 2]]))
}

function cluster(points) {
  const sorted = [...points].sort((a, b) => a[0] - b[0])
  let centres = Array.from({ length: GROUPS }, (_, i) => sorted[Math.floor((i + 0.5) / GROUPS * sorted.length)])
  let groups
  for (let step = 0; step < 14; step++) {
    groups = centres.map(() => [])
    for (const p of points) {
      let best = 0, near = Infinity
      centres.forEach((c, i) => { const d = (p[0] - c[0]) ** 2 + 2.5 * ((p[1] - c[1]) ** 2 + (p[2] - c[2]) ** 2); if (d < near) near = d, best = i })
      groups[best].push(p)
    }
    centres = groups.map((g, i) => g.length ? [0, 1, 2].map(k => g.reduce((s, p) => s + p[k], 0) / g.length) : centres[i])
  }
  return centres.map(([L, a, b], i) => ({ L, C: Math.hypot(a, b), h: Math.atan2(b, a), share: groups[i].length / points.length }))
}

const apart = (a, b) => Math.abs(Math.atan2(Math.sin(a - b), Math.cos(a - b)))

function readable(L, C, h, on, step) {
  let c = hex(L, C, h)
  while (contrast(c, on) < 4.5 && L > 0.05 && L < 0.98) c = hex(L += step, C, h)
  return c
}

export function skinFromPicture(img, { dark = false } = {}) {
  const found = cluster(pixels(img))
  const broad = [...found].sort((a, b) => b.share * (0.02 + b.C) - a.share * (0.02 + a.C))[0]
  const vivid = [...found].filter(c => c.share > 0.012).sort((a, b) => b.C - a.C)
  const you = vivid.find(c => apart(c.h, broad.h) > 0.9) ?? vivid[0]
  const second = vivid.find(c => apart(c.h, you.h) > 0.6 && c !== you) ?? broad
  // The colour for what the person changed stands alone, so the wires keep away from it.
  const wire = apart(second.h, you.h) > 0.6 ? second.h : you.h + 2.1
  const words = [wire + 2.4, wire - 2.4].sort((a, b) => apart(b, you.h) - apart(a, you.h))[0]
  const deep = [...found].sort((a, b) => a.L - b.L)[0]
  const base = Math.min(broad.C, 0.06)
  const sheet = dark ? hex(0.33, base * 0.7, broad.h) : hex(0.982, 0.008, second.h)
  const step = dark ? 0.02 : -0.02
  const youHex = hex(Math.max(0.74, you.L), Math.max(0.13, you.C * 1.15), you.h)
  return {
    id: 'picture', dark,
    glow: hex(dark ? 0.36 : 0.93, base * 0.7, second.h), ground: hex(dark ? 0.24 : 0.8, base, broad.h), rim: hex(dark ? 0.15 : 0.6, Math.min(0.09, broad.C * 1.2), broad.h),
    lamp: hex(0.985, 0.02, second.h), lit: '#ffffff', litInk: hex(0.29, 0.05, deep.h),
    sheet, well: dark ? hex(0.27, base * 0.7, broad.h) : hex(0.94, 0.018, broad.h),
    ink: dark ? hex(0.94, 0.015, broad.h) : hex(0.29, 0.055, broad.h), soft: readable(dark ? 0.7 : 0.55, 0.04, broad.h, sheet, step),
    you: youHex, youInk: contrast('#241505', youHex) > 4.5 ? '#241505' : '#ffffff',
    picture: readable(dark ? 0.72 : 0.58, Math.max(0.12, second.C), wire, sheet, step), words: readable(dark ? 0.76 : 0.52, 0.1, words, sheet, step),
    model: readable(dark ? 0.7 : 0.55, 0.03, broad.h, sheet, step), time: readable(dark ? 0.74 : 0.55, 0.13, broad.h + 0.5, sheet, step), wrong: dark ? '#ff8b7a' : '#c93a2c',
    shadow: dark ? 'rgb(0 0 0 / .5)' : `color-mix(in srgb, ${hex(0.3, 0.07, broad.h)} 34%, transparent)`,
  }
}
