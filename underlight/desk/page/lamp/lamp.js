import { Lit, readForms } from './shade.js'
import { slim as ruler } from '../knobs/slim.js'
import { act, fits, heading, look as hand, penned, written as asWritten } from '../tool/tool.js'

const css = new URL('lamp.css', import.meta.url).href, knobs = new URL('../knobs/knobs.css', import.meta.url).href
const HELD = { front: [-1, 1, true], strength: [0, 1, true], warm: [-1, 1, true], hard: [0, 1, true] }
const REACH = [-0.3, 1.3]

/** The first word lies above the lamp, where no face is, or at the foot of the picture. Below the lamp it would cover whom the lamp lights. */
export const hasRoomAbove = (y, high) => y * high > 80

/**
 * A lamp to hold over a picture. Returns an element to put where the picture was.
 *
 * `take(wait)` answers `{ picture, width, height, forms, lamps, background, second }`: the address of the picture without lamps, its own
 * size, and the lamps it was lit with before. `forms` is empty while they are still being felt; it is asked to wait then. No answer
 * puts the lamp away. `shine({ lamps, background })` gives the address of a lit picture, for a browser that cannot draw it.
 * `letter(wish)` answers what the person's AI has to know, `answered(text)` the lamps in what it wrote back; without them nothing is said of an AI.
 * `begun` holds what is not kept yet: `had` from the last time, `keep(work)` whenever it changes.
 * `keep({ lamps, background })` is called with what the person wants to stay, `away()` when they put the lamp back. `name` is what the lamp is called on the envelope.
 */
export function lamp({ shape, take, shine, keep, away, name, say, letter, answered, begun = { had: null, keep() {} } }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    ${hand}<link rel="stylesheet" href="${knobs}"><link rel="stylesheet" href="${css}">
    <form class="bench">
      <div class="stage" tabindex="0" role="application">
        <canvas></canvas><img alt="" hidden draggable="false">
        <button type="button" class="lamp" tabindex="-1"></button><button type="button" class="lamp" tabindex="-1" hidden></button>
        <p class="told" role="status" hidden></p>
      </div>
      <div class="hand">
        <p class="reason" hidden></p>
        <div class="lamps">
          <label class="which opt" data-pen="ring"><input type="radio" name="which" value="0" checked><span></span></label><label class="which opt" data-pen="ring" hidden><input type="radio" name="which" value="1"><span></span></label>
        </div>
        <div class="turned">
          <div class="rulers"></div>
          <div class="foot"><label class="far"><input type="checkbox" id="background"><span></span></label><button id="keep" class="key"></button></div>
        </div>
        <div class="asked" hidden>
          <label class="asks"></label><label class="slip"><textarea id="wish" rows="2"></textarea></label><textarea id="answer" rows="2" hidden></textarea>
          <div class="foot"><button type="button" id="copy" class="key"></button></div>
        </div>
      </div>
    </form>`
  const $ = id => root.querySelector(id), $$ = id => [...root.querySelectorAll(id)]
  const stage = $('.stage'), canvas = $('canvas'), still = $('img'), glyphs = $$('.lamp'), told = $('.told')
  stage.style.setProperty('--shape', shape)
  stage.setAttribute('aria-label', say('lamp.stage'))
  $('.lamps').append(act('plus', say('lamp.two'), { id: 'second' }), act('less', say('lamp.off'), { id: 'off', hidden: true }), act('pull', say('lamp.before'), { id: 'before' }))
  $('.far').after(act('plug', say('lamp.ai'), { id: 'ai' }))
  $('#copy').before(act('pen', say('lamp.by_myself'), { id: 'back' }))
  for (const [id, key] of [['#copy', 'copy'], ['#keep', 'keep'], ['.far span', 'background']]) $(id).textContent = say(`lamp.${key}`)
  $$('.which span').forEach((label, n) => { label.textContent = say(['lamp.one', 'lamp.two'][n]) })
  $('.bench').prepend(heading(name, () => away(), say))
  penned(root)
  asWritten($('#wish'))
  fits(host, $('.top'), $('.hand'))
  $('#ai').hidden = !letter
  glyphs.forEach((glyph, n) => glyph.setAttribute('aria-label', say(['lamp.one', 'lamp.two'][n])))
  const rulers = Object.fromEntries(Object.entries(HELD).map(([name, [low, high, ends]]) => [name, ruler({
    name: say(`lamp.${name}`), back: say('lamp.back'), ends: ends && [say(`lamp.${name}.low`), say(`lamp.${name}.high`)], low, high, turned: value => { lamps[held][name] = value; changed() }
  })]))
  $('.rulers').append(...Object.values(rulers).map(one => one.element))

  const written = () => JSON.stringify([now(), $('#wish').value])
  let lamps = [], given = [], second = null, as_it_was = '', held = 0, lit = null, due = 0, dragging = null, gone = false, before = false, ready = false, asking = 0

  const background = () => $('#background').checked
  const now = () => ({ lamps: lamps.map(one => ({ ...one })), background: background() })

  function hold(n) {
    held = n
    $$('[name=which]')[n].checked = true
    for (const name in rulers) rulers[name].set(lamps[n][name], given[n][name])
    place()
  }

  function place() {
    $$('.which')[1].hidden = $('#off').hidden = lamps.length < 2
    $('#second').hidden = lamps.length > 1
    glyphs.forEach((glyph, n) => {
      const one = lamps[n]
      glyph.hidden = !one
      if (!one) return
      glyph.style.setProperty('--x', Math.min(1, Math.max(0, one.x)))
      glyph.style.setProperty('--y', Math.min(1, Math.max(0, one.y)))
      glyph.style.setProperty('--near', one.front)
      glyph.style.setProperty('--power', one.strength)
      glyph.style.setProperty('--light', tint(one.warm))
      glyph.classList.toggle('behind', one.front < -0.05)
      glyph.classList.toggle('held', n === held && lamps.length > 1)
    })
    if (lamps[held]) {
      told.style.setProperty('--x', Math.min(1, Math.max(0, lamps[held].x)))
      told.style.setProperty('--y', Math.min(1, Math.max(0, lamps[held].y)))
      told.classList.toggle('above', hasRoomAbove(lamps[held].y, stage.clientHeight))
    }
  }

  function changed() {
    place()
    keepBegun()
    if (lit) due ||= requestAnimationFrame(() => { due = 0; paint() })
    else if (ready) { clearTimeout(asking); asking = setTimeout(ask, dragging ? 400 : 120) }
  }

  function keepBegun() {
    if (as_it_was) begun.keep(written() === as_it_was ? null : { ...now(), given, wish: $('#wish').value, far: $('.far').classList.contains('yours') })
  }

  function paint() {
    if (!lit || gone) return
    lit.draw(before ? [] : lamps, background())
  }

  async function ask() {
    const picture = await shine(now())
    if (picture && !gone) still.src = picture
  }

  function fit() {
    const { width } = stage.getBoundingClientRect()
    if (!lit?.size || !width) return
    const wide = Math.min(lit.size[0], Math.round(width * devicePixelRatio))
    if (canvas.width !== wide) Object.assign(canvas, { width: wide, height: Math.round(wide * lit.size[1] / lit.size[0]) })
    paint()
  }

  function withoutTheCard(picture) {
    lit = null
    canvas.hidden = true
    still.hidden = false
    if (picture) still.src = picture
    changed()
  }

  async function begin() {
    let answer = await take(false)
    if (gone) return
    if (!answer) return away()
    lamps = answer.lamps.map(one => ({ ...one }))
    given = answer.lamps
    second = answer.second
    $('.reason').textContent = answer.why ? [answer.by, answer.why].filter(Boolean).join(say('knobs.colon')) : ''
    $('.reason').hidden = !answer.why
    $('#background').checked = answer.background
    as_it_was = written()
    if (begun.had) {
      lamps = begun.had.lamps.map(one => ({ ...one }))
      given = begun.had.given
      touched = true
      $('#background').checked = begun.had.background
      $('.far').classList.toggle('yours', Boolean(begun.had.far))
      $('#wish').value = begun.had.wish
      $('#copy').disabled = !begun.had.wish.trim()
    }
    hold(0)
    const image = Object.assign(new Image(), { src: answer.picture })
    try { await image.decode() } catch { if (!gone) away(); return }
    if (gone) return
    try {
      lit = new Lit(canvas)
      lit.picture(image, answer.width, answer.height)
      canvas.addEventListener('webglcontextlost', () => { if (!gone) { withoutTheCard(answer.picture); tell('lamp.slow') } })
      new ResizeObserver(fit).observe(stage)
      fit()
    } catch (error) {
      console.info('the lamp is shown by still pictures:', error.message)
      withoutTheCard(answer.picture)
    }
    stage.classList.add('open')
    if (!answer.forms) tell('lamp.feeling')
    while (!answer.forms) {
      answer = await take(true)
      if (gone) return
      if (!answer) return away()
      if (!answer.forms) tell('lamp.still')
    }
    ready = true
    if (!lit) { tell('lamp.slow'); $('#keep').disabled = false; return ask() }
    try {
      lit.forms(await readForms(await fetch(answer.forms)))
    } catch (error) {
      console.info('the forms could not be read:', error.message)
      withoutTheCard(answer.picture)
      return ask()
    }
    tell(touched ? '' : 'lamp.first')
    $('#keep').disabled = false
    rise()
  }

  function rise() {
    const from = performance.now(), long = matchMedia('(prefers-reduced-motion: reduce)').matches ? 1 : 700
    const step = time => {
      if (gone || !lit) return
      const share = Math.min(1, Math.max(0, (time - from) / long))
      lit.relief = share * share * (3 - 2 * share)
      paint()
      if (share < 1) requestAnimationFrame(step)
    }
    requestAnimationFrame(step)
  }

  let touched = false
  function tell(key) {
    told.hidden = !key
    told.textContent = key ? say(key) : ''
    told.classList.toggle('beside', key === 'lamp.first')
  }

  const at = event => {
    const box = stage.getBoundingClientRect()
    return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height]
  }
  const within = value => Math.round(Math.min(REACH[1], Math.max(REACH[0], value)) * 1000) / 1000

  function move(x, y) {
    Object.assign(lamps[held], { x: within(x), y: within(y) })
    if (!touched) { touched = true; if (told.classList.contains('beside')) tell('') }
    changed()
  }

  stage.onpointerdown = event => {
    if (event.button || !lamps.length || dragging) return
    event.preventDefault()
    stage.focus({ preventScroll: true })
    stage.setPointerCapture(event.pointerId)
    const [x, y] = at(event), on = glyphs.indexOf(event.target)
    if (on >= 0) hold(on)
    dragging = { id: event.pointerId, off: [lamps[held].x - x, lamps[held].y - y], from: [event.clientX, event.clientY] }
    stage.classList.add('moving', 'by-hand')
  }
  stage.onpointermove = event => {
    if (dragging?.id !== event.pointerId) return
    if (dragging.from && Math.hypot(event.clientX - dragging.from[0], event.clientY - dragging.from[1]) < 4) return
    dragging.from = null
    const [x, y] = at(event)
    move(x + dragging.off[0], y + dragging.off[1])
  }
  stage.onpointerup = stage.onpointercancel = event => {
    if (dragging?.id !== event.pointerId) return
    dragging = null
    stage.classList.remove('moving')
    changed()
  }
  const push = by => { rulers.front.set(lamps[held].front + by); lamps[held].front = Math.min(1, Math.max(-1, Math.round((lamps[held].front + by) * 100) / 100)); changed() }
  stage.addEventListener('wheel', event => { if (lamps.length) { event.preventDefault(); push(-Math.sign(event.deltaY) * 0.05) } }, { passive: false })
  stage.onkeydown = event => {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    const deep = { PageUp: 0.1, PageDown: -0.1 }[event.key]
    if (!lamps.length || !way && !deep) return
    event.preventDefault()
    event.stopPropagation()
    stage.classList.remove('by-hand')
    if (deep) return push(deep)
    move(lamps[held].x + way[0] * 0.02, lamps[held].y + way[1] * 0.02)
  }
  root.addEventListener('keydown', event => { if (event.key === 'Escape') away() })

  const look = on => { if (before === on) return; before = on; stage.classList.toggle('before', on); if (lit) paint() }
  $('#before').onpointerdown = event => { event.target.setPointerCapture(event.pointerId); look(true) }
  $('#before').onpointerup = $('#before').onpointercancel = $('#before').onblur = () => look(false)
  $('#before').onkeydown = event => { if (event.key === ' ' || event.key === 'Enter') { event.preventDefault(); look(true) } }
  $('#before').onkeyup = () => look(false)
  $('#before').oncontextmenu = event => event.preventDefault()

  $('.lamps').onchange = event => hold(Number(event.target.value))
  $('#second').onclick = () => { if (lamps.length === 1) { lamps.push({ ...second }); given = [given[0], second]; hold(1); changed() } }
  $('#off').onclick = () => { lamps.splice(held, 1); given = given.toSpliced(held, 1); hold(0); changed() }
  $('#background').onchange = () => { $('.far').classList.add('yours'); changed() }

  const turnToAi = (step, words) => {
    $('.hand').classList.toggle('asking', Boolean(step))
    $('.turned').inert = Boolean(step)
    $('.asked').hidden = !step
    $('.slip').hidden = step === 'answer'
    $('#answer').hidden = step === 'wish'
    $('#copy').hidden = step !== 'wish'
    if (step) $('.asks').textContent = say(`lamp.${words ?? step}`)
    $('.asks').htmlFor = step || 'wish'
    $(step ? `#${step}` : '#ai').focus()
  }
  $('#ai').onclick = () => turnToAi('wish')
  $('#back').onclick = () => turnToAi('')
  $('#wish').oninput = () => { $('#copy').disabled = !$('#wish').value.trim(); keepBegun() }
  $('#copy').disabled = true
  $('#copy').onclick = async () => {
    const text = await letter($('#wish').value.trim())
    if (!text) return
    const copied = await navigator.clipboard?.writeText(text).then(() => true, () => false)
    turnToAi('answer', copied ? 'copied' : 'by_hand')
    if (!copied) Object.assign($('#answer'), { value: text }).select()
  }
  $('#answer').oninput = async () => {
    const text = $('#answer').value
    if (!text.trim()) return
    const found = await answered(text)
    if (gone || text !== $('#answer').value) return
    if (!found) { $('.asks').textContent = say('lamp.no_lamps'); return }
    lamps = found.lamps.map(one => ({ ...one }))
    given = found.lamps
    $('#background').checked = found.background
    $('#answer').value = ''
    touched = true
    tell('')
    hold(0)
    changed()
    turnToAi('')
    $('#keep').focus()
  }
  $('#keep').disabled = true
  $('form').onsubmit = event => {
    event.preventDefault()
    if (!ready) return
    $('#keep').disabled = true
    Promise.resolve(keep(now())).finally(() => { $('#keep').disabled = false })
  }
  host.leave = () => { if (gone) return; gone = true; lit?.away() }
  new MutationObserver((_, watch) => { if (!host.isConnected) { watch.disconnect(); host.leave() } }).observe(document.documentElement, { childList: true, subtree: true })
  begin()
  return host
}

/** The colour of the lamp itself, as it hangs over the picture. */
function tint(warm) {
  const [red, green, blue] = (warm > 0 ? [255, 176, 84] : [150, 196, 255]).map(end => Math.round(255 + (end - 255) * Math.abs(warm)))
  return `rgb(${red} ${green} ${blue})`
}
