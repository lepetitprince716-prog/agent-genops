import { ruler } from '../lamp/ruler.js'
import { Areas } from './areas.js'
import { coloursOf } from './palette.js'

const css = new URL('colours.css', import.meta.url).href
const FIRST = ['#f7e3d0', '#e8b89a', '#8a5a3c', '#3d3230', '#c8402f', '#e9a23b', '#f3e2a0', '#7fa468', '#5d9fb0', '#2f4b78', '#b58bb0', '#d9d6cf']
const SHOWN = 24

/**
 * The colours under a drawing, to be changed by hand. Returns an element to put where the picture was.
 *
 * `open()` answers `{ areas, lines, shade, colours }`: addresses of the areas, the lines and the shadows, and the colour of each area.
 * No answer closes it again. `keep(colours)` is called with what the person changed, `words({ idea, strength, palette })` when a model is to
 * colour the drawing, with `palette` when only the colours of another picture may be used, `away()` when the colours are put away. `strength` is how closely the model followed the lines last time.
 */
export function colours({ shape, open, keep, words, away, say, idea = '', strength = 1 }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <link rel="stylesheet" href="${css}">
    <div class="bench">
      <div class="stage" tabindex="0" role="application"><canvas></canvas><p class="told" role="status" hidden></p></div>
      <div class="hand">
        <div class="chart" role="radiogroup"></div>
        <div class="tools">
          <label class="mix"><input type="color" id="mix"><span></span></label>
          <button type="button" id="more"></button><button type="button" id="pick" aria-pressed="false"></button><button type="button" id="from" aria-pressed="false"></button><input type="file" id="picture" accept="image/*" hidden><button type="button" id="undo" disabled></button>
          <span class="end"><button type="button" id="away"></button><button type="button" id="keep" disabled></button></span>
        </div>
        <form class="ask"><label for="idea"></label><div class="line"><textarea id="idea" rows="1" maxlength="1200"></textarea><button id="go" disabled></button></div></form>
      </div>
    </div>`
  const $ = id => root.querySelector(id)
  const stage = $('.stage'), chart = $('.chart'), told = $('.told'), mix = $('#mix'), idea_ = $('#idea')
  stage.style.setProperty('--shape', shape)
  stage.setAttribute('aria-label', say('colours.stage'))
  chart.setAttribute('aria-label', say('colours.chart'))
  for (const [id, key] of [['.mix span', 'mix'], ['#more', 'more'], ['#pick', 'pick'], ['#from', 'from'], ['#undo', 'undo'], ['#away', 'away'], ['#keep', 'keep'], ['.ask > label', 'words'], ['#go', 'go']]) $(id).textContent = say(`colours.${key}`)
  let strict = strength
  const much = ruler({ name: say('colours.strength'), back: say('lamp.back'), low: 0, high: 1, turned: value => { strict = value } })
  much.set(strength, 1)
  $('.ask').append(much.element)
  idea_.value = idea

  let areas = null, now = '', order = [], only = false, filling = null, gone = false

  function lay() {
    if (!order.includes(now)) order.unshift(now)
    chart.replaceChildren(...order.map(colour => {
      const one = document.createElement('button')
      one.type = 'button'
      one.setAttribute('role', 'radio')
      one.setAttribute('aria-checked', colour === now)
      one.setAttribute('aria-label', colour)
      one.tabIndex = colour === now ? 0 : -1
      one.style.setProperty('--colour', colour)
      one.onclick = () => take(colour)
      return one
    }))
    mix.value = now
    $('.mix').style.setProperty('--colour', now)
    $('#undo').disabled = !areas.canUndo
    $('#keep').disabled = !areas.changed
  }

  function take(colour) {
    now = colour
    picking(false)
    lay()
  }

  function picking(on) {
    $('#pick').setAttribute('aria-pressed', on)
    stage.classList.toggle('picking', on)
  }

  const at = event => {
    const box = stage.getBoundingClientRect()
    return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height]
  }

  function touch(event) {
    const number = areas.at(...at(event))
    if (!number) return
    if ($('#pick').getAttribute('aria-pressed') === 'true' || event.altKey) return take(areas.colour(number))
    if (areas.colour(number) === now) return
    areas.paint([number], now, filling)
    filling ??= areas.steps
    tell('')
    lay()
  }

  stage.onpointerdown = event => {
    if (event.button || !areas) return
    event.preventDefault()
    stage.focus({ preventScroll: true })
    stage.setPointerCapture(event.pointerId)
    filling = null
    touch(event)
  }
  stage.onpointermove = event => {
    if (!areas) return
    if (stage.hasPointerCapture(event.pointerId) && !stage.classList.contains('picking')) return touch(event)
    areas.hover(areas.at(...at(event)))
  }
  stage.onpointerleave = () => areas?.hover(0)
  stage.onkeydown = event => {
    const way = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
    if (!areas || !way && event.key !== 'Enter' && event.key !== ' ') return
    event.preventDefault()
    event.stopPropagation()
    if (way) return areas.hover(Math.min(areas.count, Math.max(1, areas.under + way)))
    if (areas.under) { areas.paint([areas.under], now); lay() }
  }
  chart.onkeydown = event => {
    const way = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key]
    if (!way) return
    event.preventDefault()
    event.stopPropagation()
    const all = [...chart.children], next = all[(all.findIndex(one => one.tabIndex === 0) + way + all.length) % all.length]
    take(next.getAttribute('aria-label'))
    chart.querySelector('[tabindex="0"]').focus()
  }
  root.addEventListener('keydown', event => {
    if (event.key === 'Escape') away()
    if (event.key === 'z' && (event.ctrlKey || event.metaKey) && root.activeElement !== idea_) { event.preventDefault(); $('#undo').click() }
  })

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
  $('#more').onclick = () => { now = other(now); lay(); mix.focus(); mix.showPicker?.() }
  $('#pick').onclick = () => picking($('#pick').getAttribute('aria-pressed') !== 'true')
  const keepTo = colours => {
    only = Boolean(colours)
    $('#from').setAttribute('aria-pressed', only)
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
  $('#away').onclick = () => away()
  $('#keep').onclick = () => {
    $('#keep').disabled = true
    Promise.resolve(keep(areas.told())).finally(() => { if (!gone) lay() })
  }
  const grow = () => { idea_.style.height = 'auto'; idea_.style.height = `${idea_.scrollHeight}px`; $('#go').disabled = !idea_.value.trim() }
  idea_.oninput = grow
  $('.ask').onsubmit = event => {
    event.preventDefault()
    if (!idea_.value.trim()) return
    $('#go').disabled = true
    Promise.resolve(words({ idea: idea_.value.trim(), strength: strict, palette: only && order })).finally(() => { if (!gone) grow() })
  }
  idea_.onkeydown = event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); $('.ask').requestSubmit() } }

  function tell(key) {
    told.hidden = !key
    told.textContent = key ? say(key) : ''
  }

  async function begin() {
    $('.tools').inert = true
    tell('colours.looking')
    const answer = await open()
    if (gone) return
    if (!answer) return away()
    try { areas = await Areas.open($('canvas'), answer) } catch (error) { console.info('the colours could not be opened:', error); if (!gone) away(); return }
    if (gone) return
    const used = areas.chart()
    order = [...new Set([...used.slice(0, SHOWN), ...(used.length < 2 ? FIRST : [])])]
    now = used.length < 2 ? FIRST[0] : used[0]
    stage.classList.add('open')
    $('.tools').inert = false
    tell('colours.first')
    grow()
    lay()
  }

  new MutationObserver((_, watch) => { if (!host.isConnected) { watch.disconnect(); gone = true } }).observe(document.documentElement, { childList: true, subtree: true })
  begin()
  return host
}

/** A new colour starts beside the one in the hand, so that the two can be told apart. */
function other(colour) {
  const value = parseInt(colour.slice(1), 16)
  return `#${[16, 8, 0].map(bits => { const part = value >> bits & 255; return Math.round(part > 128 ? part * 0.8 : part + 40).toString(16).padStart(2, '0') }).join('')}`
}
