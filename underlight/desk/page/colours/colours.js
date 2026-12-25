import { slim as ruler } from '../knobs/slim.js'
import { Areas } from './areas.js'
import { coloursOf } from './palette.js'
import { beside } from './beside.js'
import { act, choice, fits, heading, look, penned, written } from '../tool/tool.js'
import { composes } from '../dom.js'

const css = new URL('colours.css', import.meta.url).href, knobs = new URL('../knobs/knobs.css', import.meta.url).href
const FIRST = ['#f7e3d0', '#e8b89a', '#8a5a3c', '#3d3230', '#c8402f', '#e9a23b', '#f3e2a0', '#7fa468', '#5d9fb0', '#2f4b78', '#b58bb0', '#d9d6cf']
const SHOWN = 16
/** From this shape on the other picture lies under the drawing, not beside it. */
const WIDE = 1.15

/**
 * The colours under a drawing, to be changed by hand. Returns an element to put where the picture was.
 *
 * `open()` answers `{ areas, lines, shade, colours }`: addresses of the areas, the lines and the shadows, and the colour of each area.
 * No answer closes it again. `keep(colours)` is called with what the person changed, `words({ idea, strength, palette })` when a model is to
 * colour the drawing, with `palette` when only the colours of another picture may be used, `close(line)` answers like `open` after a line has closed an open outline, with `divided`, `away()` when the colours are put away, `name` what this is called on the envelope. `strength` is how closely the model followed the lines last time; without it nobody is asked. `begun` holds what is not kept yet: `had` from the last time, `keep(work)` whenever it changes.
 * `like` lays a second picture beside the drawing, whose colours it is to get: see `beside.js`.
 */
export function colours({ begun, shape, open, close, keep, words, away, name, say, idea = '', strength = null, like = null }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    ${look}<link rel="stylesheet" href="${knobs}"><link rel="stylesheet" href="${css}">
    <div class="bench">
      <div class="stage" tabindex="0" role="application"><canvas></canvas></div>
      <p class="told" role="status" hidden></p>
      <div class="hand">
        <div class="chart" role="radiogroup"></div>
        <div class="tools">
          <label class="mix"><input type="color" id="mix"><span></span></label>
          <input type="file" id="picture" accept="image/png,image/jpeg,image/webp" hidden>
        </div>
        <form class="ask" id="ask"><label class="slip"><textarea id="idea" rows="1" maxlength="1200"></textarea></label></form>
        <div class="foot"><button type="button" id="keep" class="key" disabled></button><button id="go" form="ask" class="key" disabled></button></div>
      </div>
    </div>`
  const $ = id => root.querySelector(id)
  const stage = $('.stage'), chart = $('.chart'), told = $('.told'), mix = $('#mix'), idea_ = $('#idea')
  stage.style.setProperty('--shape', shape)
  host.classList.toggle('upright', !like && shape < 1)
  $('.bench').prepend(heading(name, () => leave(), say))
  $('.tools').append(act('undo', say('colours.undo'), { id: 'undo', disabled: true }))
  $('#picture').before(...['pick', 'from', 'close'].map(id => choice('', { id })))
  penned(root)
  const other_ = like && beside({ ...like, say, told: (key, given) => tell(key, given) })
  if (like) {
    $('.bench').classList.add('like', like.done ? 'done' : 'first', shape > WIDE ? 'over' : 'side')
    $('.ask').hidden = $('#go').hidden = $('#from').hidden = true
    $('.hand').hidden = !like.done
    if (!like.done) stage.removeAttribute('tabindex')
    $('.hand').before(other_.element)
    host.bring = other_.bring
  }
  fits(host, $('.top'), told, $('.hand'), ...like && shape > WIDE ? [other_.element] : [])
  stage.setAttribute('aria-label', say('colours.stage'))
  Object.assign(idea_, { placeholder: say('colours.words'), ariaLabel: say('colours.words') })
  chart.setAttribute('aria-label', say('colours.chart'))
  for (const [id, key] of [['.mix span', 'mix'], ['#pick span', 'pick'], ['#from span', 'from'], ['#close span', 'close'], ['#keep', 'keep'], ['#go', 'go']]) $(id).textContent = say(`colours.${key}`)
  let strict = strength
  if (strength !== null) {
    const much = ruler({ name: say('colours.strength'), back: say('lamp.back'), low: 0, high: 1, turned: value => { strict = value } })
    much.set(strength, 1)
    $('.ask').append(much.element)
  }
  written(idea_)
  idea_.value = begun.had?.idea ?? idea

  let areas = null, now = '', order = [], only = false, filling = null, gone = false

  const more = document.createElement('button')
  Object.assign(more, { type: 'button', id: 'more', textContent: '+', title: say('colours.more'), ariaLabel: say('colours.more') })
  more.onclick = () => { now = other(now); lay(); mix.focus(); mix.showPicker?.() }

  function lay() {
    if (!order.includes(now)) order.unshift(now)
    chart.replaceChildren(...order.map(colour => {
      const one = document.createElement('button')
      one.type = 'button'
      one.className = 'swatch'
      one.dataset.pen = 'ring'
      one.setAttribute('role', 'radio')
      one.setAttribute('aria-checked', colour === now)
      one.setAttribute('aria-label', colour)
      one.tabIndex = colour === now ? 0 : -1
      one.style.setProperty('--colour', colour)
      one.onclick = () => take(colour)
      one.onpointerdown = event => carry(event, one, colour)
      return one
    }), more)
    mix.value = now
    $('.mix').style.setProperty('--colour', now)
    $('#undo').disabled = !areas.canUndo
    buttons()
    keepBegun()
  }

  /** The one button belongs to the way that was begun: what was painted by hand, or the words for a model. */
  function buttons() {
    const said = Boolean(idea_.value.trim())
    $('#keep').disabled = !areas?.changed
    $('#keep').hidden = !like && !areas?.changed
    $('#keep').classList.toggle('low', said)
    $('#go').disabled = !said || !areas
    $('#go').hidden = Boolean(like) || !said && Boolean(areas?.changed)
    $('.slip').classList.toggle('empty', !idea_.value)
  }

  const keepBegun = () => areas && begun.keep(areas.changed || only || idea_.value !== idea ? { colours: Array.from(areas.now), order, now, only, idea: idea_.value } : null)

  /** One colour laid on another: the two change places in the whole drawing. */
  function swap(one, two) {
    const [first, second] = [areas.having(one), areas.having(two)]
    if (one === two || !first.length && !second.length) return
    areas.paint(first, two)
    areas.paint(second, one, areas.steps)
    order = order.map(colour => colour === one ? two : colour === two ? one : colour)
    lay()
  }

  function carry(event, one, colour) {
    if (event.button || !areas) return
    const from = [event.clientX, event.clientY]
    let over = null, carried = false
    one.setPointerCapture(event.pointerId)
    one.onpointermove = event => {
      const [x, y] = [event.clientX - from[0], event.clientY - from[1]]
      if (!carried && Math.hypot(x, y) < 6) return
      carried = true
      one.classList.add('carried')
      one.style.translate = `${x}px ${y}px`
      const under = [...chart.children].find(other => other !== one && other !== more && within(other.getBoundingClientRect(), event))
      if (under === over) return
      over?.classList.remove('meets')
      under?.classList.add('meets')
      over = under
    }
    one.onlostpointercapture = () => {
      one.onpointermove = one.onlostpointercapture = null
      if (!carried) return
      const target = over?.getAttribute('aria-label')
      one.onclick = null
      if (target) swap(colour, target)
      else lay()
    }
  }

  function take(colour) {
    now = colour
    picking(false)
    closing(false)
    lay()
  }

  const does = id => $(id).getAttribute('aria-pressed') === 'true'

  function picking(on) {
    $('#pick').setAttribute('aria-pressed', on)
    if (on) closing(false)
    stage.classList.toggle('picking', on || does('#close'))
  }

  function closing(on) {
    if (on === does('#close')) return
    $('#close').setAttribute('aria-pressed', on)
    if (on) { picking(false); areas.hover(0) }
    stage.classList.toggle('picking', on || does('#pick'))
    tell(on ? 'colours.close_how' : '')
  }

  /** One stroke over the opening. Where a figure is open twice, the next stroke is asked for at once. */
  async function shut() {
    const line = areas.line
    if (line.length > 1) {
      $('.tools').inert = true
      tell('colours.looking')
      const answer = await close(line)
      if (gone) return
      $('.tools').inert = false
      if (answer) await areas.divide(answer)
      if (answer?.divided) closing(false)
      else tell(answer ? 'colours.still' : 'colours.close_how')
    }
    areas.line = null
    areas.draw()
    lay()
  }

  const at = event => {
    const box = stage.getBoundingClientRect()
    return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height]
  }

  function touch(event) {
    const number = areas.at(...at(event))
    if (!number) return
    if (does('#pick') || event.altKey) return take(areas.colour(number))
    const meant = areas.around(...at(event)).filter(one => areas.colour(one) !== now)
    if (!meant.length) return
    areas.paint(meant, now, filling)
    if (filling === null) tell(areas.leaks(...at(event)) ? 'colours.leaks' : '')
    filling ??= areas.steps
    areas.hover(number, now)
    lay()
  }

  stage.onpointerdown = event => {
    if (event.button || !areas || like && !like.done) return
    event.preventDefault()
    stage.focus({ preventScroll: true })
    stage.setPointerCapture(event.pointerId)
    if (does('#close')) { areas.line ??= [at(event)]; return }
    filling = null
    touch(event)
  }
  stage.onpointermove = event => {
    if (!areas || like && !like.done) return
    if (does('#close')) {
      if (!areas.line || !stage.hasPointerCapture(event.pointerId)) return
      areas.line.push(at(event).map(side => Math.min(1, Math.max(0, side))))
      return areas.draw()
    }
    if (stage.hasPointerCapture(event.pointerId) && !stage.classList.contains('picking')) return touch(event)
    const under = areas.at(...at(event))
    areas.hover(does('#pick') ? 0 : under, now)
  }
  stage.onlostpointercapture = () => { if (does('#close') && areas.line && !$('.tools').inert) shut() }
  stage.onpointerleave = () => areas?.hover(0)
  stage.onkeydown = event => {
    const way = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
    if (!areas || like && !like.done || !way && event.key !== 'Enter' && event.key !== ' ') return
    event.preventDefault()
    event.stopPropagation()
    if (way) return areas.hover(Math.min(areas.count, Math.max(1, areas.under + way)), now)
    if (areas.under) { areas.paint([areas.under], now); lay() }
  }
  chart.onkeydown = event => {
    const way = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
    if (!way) return
    event.preventDefault()
    event.stopPropagation()
    if (event.shiftKey) {
      const at = order.indexOf(now), next = order[(at + way + order.length) % order.length]
      swap(now, next)
      lay()
      return chart.querySelector('[tabindex="0"]').focus()
    }
    const all = [...chart.children], next = all[(all.findIndex(one => one.tabIndex === 0) + way + all.length) % all.length]
    take(next.getAttribute('aria-label'))
    chart.querySelector('[tabindex="0"]').focus()
  }
  root.addEventListener('keydown', event => {
    if (event.key === 'Escape') does('#close') ? closing(false) : leave()
    if (event.key === 'z' && (event.ctrlKey || event.metaKey) && root.activeElement !== idea_) { event.preventDefault(); $('#undo').click() }
  })

  const leave = () => away()

  let mixing = null
  mix.oninput = () => {
    const was = now
    now = mix.value
    order = [...new Set(order.map(colour => colour === was ? now : colour))]
    const all = areas.having(was)
    if (all.length) { areas.paint(all, now, mixing); mixing ??= areas.steps }
    lay()
  }
  mix.onchange = () => { mixing = null }
  $('#pick').onclick = () => picking(!does('#pick'))
  $('#close').onclick = () => closing(!does('#close'))
  const keepTo = colours => {
    only = Boolean(colours)
    $('#from').setAttribute('aria-pressed', only)
    $('#from').classList.toggle('yours', only)
    tell(only ? 'colours.only' : '')
  }
  $('#from').onclick = () => { if (only) keepTo(null); else $('#picture').click() }
  $('#picture').onchange = async event => {
    const [file] = event.target.files
    event.target.value = ''
    const found = file && await coloursOf(file).catch(() => null)
    if (gone || !file || !areas) return
    if (!found?.length) return tell('colours.no_picture')
    order = found
    now = found[0]
    keepTo(found)
    lay()
  }
  $('#undo').onclick = () => { areas.undo(); lay() }
  $('#keep').onclick = () => {
    $('#keep').disabled = true
    Promise.resolve(keep(areas.told())).finally(() => { if (host.isConnected) lay() })
  }
  idea_.oninput = () => { buttons(); keepBegun() }
  $('.ask').onsubmit = event => {
    event.preventDefault()
    if (!idea_.value.trim()) return
    $('#go').disabled = true
    Promise.resolve(words({ idea: idea_.value.trim(), strength: strict, palette: only && order })).finally(() => { if (!gone) buttons() })
  }
  idea_.onkeydown = event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); $('.ask').requestSubmit() } }

  function tell(key, given) {
    told.hidden = !key
    told.textContent = key ? say(key, given) : ''
  }

  async function begin() {
    $('.tools').inert = true
    tell('colours.looking')
    const answer = await open()
    if (gone) return
    if (!answer) return away()
    try { areas = await Areas.open($('canvas'), answer) } catch (error) { console.info('the colours could not be opened:', error); if (!gone) away(); return }
    if (gone) return
    const had = begun.had?.colours.length === areas.now.length && begun.had
    if (had) { areas.now.set(had.colours); areas.draw() }
    const used = areas.chart().slice(0, SHOWN)
    order = [...new Set([...used, ...FIRST])].slice(0, Math.max(used.length, SHOWN - 3))
    now = order.find(colour => colour !== '#ffffff')
    if (had) ({ order, now } = had)
    stage.classList.add('open')
    $('.tools').inert = false
    other_?.ready()
    if (like && !like.done) return tell('')
    tell(like ? 'colours.swap' : 'colours.first')
    if (had?.only) keepTo(order)
    lay()
  }

  new MutationObserver((_, watch) => { if (!host.isConnected) { watch.disconnect(); gone = true } }).observe(document.documentElement, { childList: true, subtree: true })
  begin()
  return host
}

const within = (box, { clientX: x, clientY: y }) => x > box.left - 4 && x < box.right + 4 && y > box.top - 4 && y < box.bottom + 4

/** A new colour starts beside the one in the hand, so that the two can be told apart. */
function other(colour) {
  const value = parseInt(colour.slice(1), 16)
  return `#${[16, 8, 0].map(bits => { const part = value >> bits & 255; return Math.round(part > 128 ? part * 0.8 : part + 40).toString(16).padStart(2, '0') }).join('')}`
}
