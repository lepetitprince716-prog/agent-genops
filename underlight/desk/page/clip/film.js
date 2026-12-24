import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, filmOf, nameOf, pictureAt, show } from '../state.js'
import { act as ask } from '../actions.js'
import { icon } from '../icons.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('clip.css', import.meta.url).href }))

export const address = file => `/api/view?${new URLSearchParams({ filename: file.split('/').at(-1), subfolder: file.split('/').slice(0, -1).join('/'), type: 'output' })}`

let now = null

/** The picture the person looks at in the clip on the table becomes one of its own, on top. */
export async function keepFrame(version, frame = now?.frame()) {
  now?.pause()
  return ask('keep_frame', { sheet: desk.sheet.id, version: version.id, frame: frame ?? 0 })
}

/** The clip lies there like a picture. It plays while one looks, and its time is one pencil line below it. */
export function film(version, width) {
  const piece = filmOf(version), still = matchMedia('(prefers-reduced-motion: reduce)').matches
  const { rate = 16, frames = 0 } = piece.facts
  const video = h('video', { src: address(piece.file), poster: pictureAt(nameOf(desk.sheet.id, version.id), version.picture, width), loop: true, muted: true, playsinline: true, preload: 'auto', 'aria-label': version.idea })
  const start = h('button', { type: 'button', class: 'start-film', onclick: toggle })
  const line = h('div', { class: 'reel', role: 'slider', tabindex: '0', 'aria-label': say('clip.time'), 'aria-valuemin': '0', onkeydown: keys }, h('span', { class: 'drawn', 'data-pen': 'lead' }), h('i'))
  const told = h('span', { class: 'quiet at' })
  const count = () => frames || Math.max(1, Math.round((video.duration || 1) * rate))
  let at = 0, wanted = !still, held = false

  function sign() {
    start.replaceChildren(icon(video.paused ? 'play' : 'pause'))
    start.setAttribute('aria-label', say(video.paused ? 'clip.play' : 'clip.pause'))
  }

  const frame = () => Math.min(count() - 1, Math.max(0, Math.floor(video.currentTime * rate + .01)))

  function lie() {
    const last = count() - 1, share = held || video.paused ? at / (last || 1) : Math.min(1, video.currentTime / ((last || 1) / rate))
    line.style.setProperty('--at', share.toFixed(4))
    told.textContent = say('clip.seconds', { count: (at / rate).toFixed(video.paused ? 2 : 1) })
    line.setAttribute('aria-valuenow', at)
    line.setAttribute('aria-valuetext', told.textContent)
  }
  function go(to) {
    at = Math.min(count() - 1, Math.max(0, to))
    video.currentTime = (at + .5) / rate
    lie()
  }
  function step(by) { wanted = false; video.pause(); go(at + by) }
  function toggle() {
    if (desk.open || desk.turning || desk.connecting) { Object.assign(desk, { open: '', turning: false, connecting: false, letterOut: false }); return show() }
    wanted = video.paused
    wanted ? video.play().catch(() => {}) : video.pause()
  }
  function keys(event) {
    const by = { ArrowLeft: -1, ArrowRight: 1, PageUp: -rate, PageDown: rate, Home: -1e6, End: 1e6 }[event.key]
    if (event.key === ' ' || event.key === 'Enter') toggle()
    else if (by) step(by)
    else return
    event.preventDefault()
    event.stopPropagation()
  }
  function run() {
    if (!video.isConnected) return
    if (!video.paused && !held) { at = frame(); lie() }
    requestAnimationFrame(run)
  }
  const under = event => { const { left, width } = line.getBoundingClientRect(); return Math.round((event.clientX - left) / width * (count() - 1)) }
  line.onpointerdown = event => {
    if (event.button) return
    line.setPointerCapture(event.pointerId)
    held = true
    wanted = false
    video.pause()
    go(under(event))
  }
  line.onpointermove = event => { if (held) go(under(event)) }
  line.onpointerup = line.onpointercancel = () => { held = false }

  video.onclick = toggle
  video.onplay = video.onpause = () => { sign(); if (video.paused && !held) lie() }
  sign()
  video.onloadedmetadata = () => {
    line.setAttribute('aria-valuemax', count() - 1)
    line.append(...Array.from({ length: count() }, (_, place) => h('b', { class: place % rate ? '' : 'whole', style: `left:${place / (count() - 1 || 1) * 100}%` }, place % rate === 0 && place ? String(place / rate) : '')))
    lie()
    run()
  }
  new IntersectionObserver(([seen]) => { if (seen.isIntersecting && wanted) video.play().catch(() => {}); else video.pause() }, { threshold: .4 }).observe(video)

  now = { frame: () => at, pause: () => { wanted = false; video.pause() } }
  return [
    h('div', { class: 'view plays-here' }, video),
    h('div', { class: 'film-line' }, start, line, h('div', { class: 'by-one' }, h('button', { type: 'button', class: 'step', 'aria-label': say('clip.before'), onclick: () => step(-1) }, icon('step')), told, h('button', { type: 'button', class: 'step on', 'aria-label': say('clip.after'), onclick: () => step(1) }, icon('step'))))
  ]
}
