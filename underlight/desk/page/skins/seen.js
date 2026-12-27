import { remember, remembered } from '../dom.js'
import { view } from '../state.js'

/**
 * For a skin that says `--follows: pictures`: `--seen-a` and `--seen-b` are the hue of the pictures in sight, `--seen` how far the room goes by them. `palette.py` makes the colours out of it.
 * Pictures that are nearly grey leave the room as the theme has it. A page begins as the last one ended, so that the room does not turn before one's eyes.
 */
const KEPT = 'underlight-seen', SMALL = 12, LEAST = 120, MOST = .04, GREY = .02, RESTS = 140
const root = document.documentElement, known = new Map()
let pen = null, soon = 0, last = ''

const lay = said => said.split(' ').forEach((value, place) => root.style.setProperty(['--seen-a', '--seen-b', '--seen'][place], value))
if (/^(-?[\d.]+ ){2}[\d.]+$/.test(remembered(KEPT) ?? '')) lay(last = remembered(KEPT))

const linear = value => (value /= 255) <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4
/** What a colour has beside its lightness, in OKLab. */
function hue(red, green, blue) {
  const [r, g, b] = [red, green, blue].map(linear)
  const [l, m, s] = [.4122214708 * r + .5363325363 * g + .0514459929 * b, .2119034982 * r + .6806995451 * g + .1073969566 * b, .0883024619 * r + .2817188376 * g + .6299787005 * b].map(Math.cbrt)
  return [1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s]
}

function hueOf(img) {
  const name = img.currentSrc
  if (!known.has(name)) {
    pen ??= new OffscreenCanvas(SMALL, SMALL).getContext('2d', { willReadFrequently: true })
    pen.drawImage(img, 0, 0, SMALL, SMALL)
    const { data } = pen.getImageData(0, 0, SMALL, SMALL), sum = [0, 0]
    for (let at = 0; at < data.length; at += 4) hue(data[at], data[at + 1], data[at + 2]).forEach((part, place) => { sum[place] += part / SMALL / SMALL })
    known.set(name, sum)
  }
  return known.get(name)
}

function areaOf(img) {
  const { left, right, top, bottom } = img.getBoundingClientRect()
  return Math.max(0, Math.min(right, innerWidth) - Math.max(left, 0)) * Math.max(0, Math.min(bottom, innerHeight) - Math.max(top, 0))
}

function look() {
  soon = 0
  if (getComputedStyle(root).getPropertyValue('--follows').trim() !== 'pictures') return
  const all = [...document.querySelectorAll('#stage img')].filter(img => img.complete && img.naturalWidth && img.offsetWidth > LEAST && img.checkVisibility({ visibilityProperty: true })).map(img => [img, areaOf(img)]).filter(([, area]) => area)
  // a tool that draws the picture itself has none to look at, and works in the room it was opened in
  if (!all.length && !document.body.classList.contains('blank-room')) return
  const whole = all.reduce((sum, [, area]) => sum + area, 0), mean = [0, 0]
  for (const [img, area] of all) hueOf(img).forEach((part, place) => { mean[place] += part * area / whole })
  const strong = Math.hypot(...mean), less = Math.min(1, MOST / (strong || 1))
  const [a, b] = mean.map(part => (part * less).toFixed(4)), much = Math.min(1, strong / GREY).toFixed(2), now = `${a} ${b} ${much}`
  if (now === last) return
  lay(last = now)
  remember(KEPT, now)
}

const lookSoon = () => { soon ||= setTimeout(look, RESTS) }
view(lookSoon)
for (const what of ['scrollend', 'load']) document.addEventListener(what, lookSoon, true)
addEventListener('resize', lookSoon)
