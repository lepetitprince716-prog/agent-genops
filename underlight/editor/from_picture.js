import { contrast, hex, rgbToLab } from './oklab.js'

const SIDE = 96, GROUPS = 9, READABLE = 5.6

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

/** The colour itself, or the nearest lighter or darker one that can be read on all of these papers. */
function readable(L, C, h, papers, step) {
  let c = hex(L, C, h)
  while (papers.some(on => contrast(c, on) < READABLE) && L > 0.05 && L < 0.98) c = hex(L += step, C, h)
  return c
}

const clear = (colour, by) => `rgb(${[1, 3, 5].map(at => parseInt(colour.slice(at, at + 2), 16)).join(' ')} / ${by})`

export function skinFromPicture(img, { dark = false } = {}) {
  const found = cluster(pixels(img))
  const broad = [...found].sort((a, b) => b.share * (0.02 + b.C) - a.share * (0.02 + a.C))[0]
  const vivid = [...found].filter(c => c.share > 0.012).sort((a, b) => b.C - a.C)
  const own = vivid.find(c => apart(c.h, broad.h) > 0.9) ?? vivid[0]
  const second = vivid.find(c => apart(c.h, own.h) > 0.6 && c !== own) ?? broad
  // The colour for what the person changed stands alone, so the wires keep away from it.
  const wire = apart(second.h, own.h) > 0.6 ? second.h : own.h + 2.1
  const words = [wire + 2.4, wire - 2.4].sort((a, b) => apart(b, own.h) - apart(a, own.h))[0]
  const deep = [...found].sort((a, b) => a.L - b.L)[0]
  const base = Math.min(broad.C, 0.06)
  const sheet = dark ? hex(0.33, base * 0.7, broad.h) : hex(0.982, 0.008, second.h), well = dark ? hex(0.27, base * 0.7, broad.h) : hex(0.94, 0.018, broad.h)
  const step = dark ? 0.02 : -0.02, papers = [sheet, well], on = (L, C, h) => readable(L, C, h, papers, step)
  const you = hex(Math.max(0.74, own.L), Math.max(0.13, own.C * 1.15), own.h), lamp = hex(0.985, 0.02, second.h), lit = dark ? hex(0.985, 0.012, second.h) : '#ffffff'
  const litInk = hex(0.27, 0.04, deep.h), ink = dark ? hex(0.94, 0.015, broad.h) : litInk, picture = on(dark ? 0.76 : 0.52, Math.max(0.12, second.C), wire)
  const drawFar = dark ? hex(0.42, base * 0.6, broad.h) : hex(0.91, 0.015, broad.h), drawNear = dark ? hex(0.48, base * 0.6, broad.h) : '#ffffff', drawInk = readable(dark ? 0.95 : 0.29, 0.015, broad.h, [drawNear, drawFar], step)
  return {
    id: 'picture', dark,
    glow: hex(dark ? 0.29 : 0.81, base * 0.7, second.h), ground: hex(dark ? 0.215 : 0.75, base * 0.8, broad.h), rim: hex(dark ? 0.16 : 0.65, Math.min(0.07, broad.C), broad.h),
    lamp, lit, litInk, litSoft: readable(0.46, 0.03, deep.h, [lit], -0.02), sheet, well, ink, soft: on(dark ? 0.86 : 0.47, 0.02, broad.h),
    pencil: dark ? hex(0.87, 0.02, broad.h) : litInk, graphite: hex(0.37, 0.03, deep.h), tickOff: hex(dark ? 0.6 : 0.66, 0.03, broad.h), tickLit: hex(0.66, 0.03, broad.h),
    open: dark ? hex(0.445, base * 0.7, broad.h) : hex(0.865, 0.016, broad.h), drawNear, drawFar, drawInk, drawLine: hex(dark ? 0.8 : 0.59, 0.03, broad.h), keyOff: dark ? hex(0.86, 0.02, broad.h) : litInk, keyOffInk: dark ? litInk : lit,
    you, youOff: dark ? hex(Math.max(0.7, own.L - 0.04), Math.max(0.12, own.C), own.h) : you, youInk: contrast('#241505', you) > READABLE ? '#241505' : '#ffffff',
    picture, words: on(dark ? 0.78 : 0.5, 0.1, words), model: on(dark ? 0.76 : 0.5, 0.03, broad.h), time: on(dark ? 0.78 : 0.5, 0.13, broad.h + 0.5), wrong: dark ? '#ff9a8b' : '#b32a1d', wrongInk: dark ? '#2a0a06' : '#ffffff',
    arrow: picture, arrowLit: dark ? hex(0.9, 0.06, wire) : picture, run: hex(0.55, 0.16, wire), bar: sheet, barWell: well,
    shadow: dark ? 'rgb(0 0 0 / .55)' : clear(hex(0.3, 0.05, broad.h), 0.42), side: clear(lamp, 1).slice(4, -4), sideBy: dark ? '.2' : '0', leafOff: dark ? '#04090a' : hex(0.56, 0.04, broad.h), leafLit: hex(0.72, 0.05, second.h), leafBy: dark ? '13%' : '22%', veil: dark ? '.24' : '0',
    halo: dark ? `0 0 10px 1px ${clear(lamp, 0.62)}, 0 0 58px 12px ${clear(hex(0.89, 0.04, second.h), 0.3)}, 0 0 210px 60px ${clear(hex(0.82, 0.05, second.h), 0.17)}` : '0 0 0 1px #fff, 0 0 12px 3px rgb(255 255 255 / .9), 0 0 60px 18px rgb(255 255 255 / .6), 0 0 190px 60px rgb(255 255 255 / .3)',
  }
}
