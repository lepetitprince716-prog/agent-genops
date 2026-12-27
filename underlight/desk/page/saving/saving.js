import { choice, mine, paper } from './paper.js'
import { act, heading, look as hand, penned } from '../tool/tool.js'

const sheet = new URL('saving.css', import.meta.url).href
const element = (tag, given = {}, ...inside) => {
  const made = Object.assign(document.createElement(tag), given)
  made.append(...inside)
  return made
}
const between = value => Math.min(1, Math.max(0, value))

/**
 * Where a finished picture goes. Returns an element to put where the picture was.
 *
 * `picture` is its address and `ratio` its width by its height. `look({ place, at })` answers what the operation `show_save` does: at once with the places when no place is given, later with what one place does to the picture. `keep({ place, folder })` what `save_as` does; no answer means that
 * a trouble was told elsewhere. `reveal(file)` opens its folder, `enlarge(card)` makes the picture bigger, `away()` puts this away. `name` is what it is called on the envelope.
 * `hands` are the groups the person chose from before; `look` hears them too.
 * With `printing` only what can be held in the hand is offered, with the print in its true size beside it.
 */
export function saving({ picture, ratio, look, keep, reveal, enlarge, away, name, say, language, printing = false, hands = [] }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    ${hand}<link rel="stylesheet" href="${sheet}">
    <form class="bench">
      <div class="stage"><div class="cut"><div class="view" tabindex="-1"><img alt="" draggable="false"><div class="window" hidden></div></div><i class="marks" hidden></i></div><p class="says" hidden></p></div>
      <div class="told" role="status"><p></p></div>
      <div class="places" role="radiogroup"></div>
      <label class="folder"><span></span><input spellcheck="false" autocomplete="off"></label>
      <div class="foot"><p class="kept" role="status"></p><button id="keep" class="key"></button></div>
    </form>`
  const $ = id => root.querySelector(id)
  $('#keep').append(element('span', { textContent: say('saving.keep') }), element('small'))
  $('.told').append(act('plus', say('saving.enlarge'), { id: 'enlarge', hidden: true }))
  $('.kept').after(act('file', say('saving.reveal'), { id: 'reveal', hidden: true }))
  $('.says').textContent = say('saving.cut')
  $('.bench').prepend(heading(name, away, say))
  penned(root)
  $('.folder span').textContent = say('saving.folder')
  $('.places').setAttribute('aria-label', say('saving.where'))
  $('.view').setAttribute('aria-label', say('saving.move'))
  const image = $('img'), frame = $('.window'), view = $('.view')
  const number = value => value.toLocaleString(language, { maximumFractionDigits: 1, useGrouping: false })
  hands = new Set(hands)
  let now = null, asked = 0, prints = null

  async function turn(place, at) {
    const mine = ++asked
    host.classList.add('busy')
    kept()
    $('#keep').disabled = !place
    if (place && !at) $('.told p').textContent = printing ? '' : say('saving.looking', { place: say(`export.place.${place}`) })
    const seen = await look({ place, at, hands: [...hands] })
    if (mine !== asked) return
    if (seen?.only_places) {
      now = seen
      if (printing) return print()
      lay()
      return turn(seen.place)
    }
    host.classList.remove('busy')
    $('#keep').disabled = !now
    if (!seen) {
      if (now) choose(now.place)
      return void ($('.told p').textContent = '')
    }
    now = seen
    lay()
  }

  function print() {
    prints = paper({ things: now.things, say, language, turn, hands })
    $('.places').replaceWith(prints.choices)
    $('.stage').append(prints.scene)
    $('.bench').classList.add('printing')
    prints.begin(now.place)
  }

  function lay() {
    if (!prints && !$('.places').children.length) { $('.places').append(...now.places.map(tile)); $('.places').classList.toggle('yours', hands.has('place')) }
    if (!prints) choose(now.place)
    const source = now.picture || picture
    if (image.src !== source) image.src = source
    frame.hidden = !now.window
    if (now.window) put(now.window)
    marks()
    prints?.show(now)
    const free = now.room?.some(room => room > 0.01)
    view.classList.toggle('free', Boolean(free))
    view.tabIndex = free ? 0 : -1
    $('.says').hidden = !prints || !free
    if (document.activeElement !== host || root.activeElement !== $('.folder input')) $('.folder input').value = short()
    if (!now.only_places) $('.told p').textContent = sentences().join(/^(zh|ja)/.test(language) ? '' : ' ')
    $('#enlarge').hidden = !(now.soft && now.enlarge)
    $('#keep small').textContent = now.fetches ? say('desk.get_first', { size: now.fetches }) : ''
    kept()
  }

  /** Where a print shop cuts, shown as it draws it. */
  function marks() {
    const shown = Boolean(prints) && now.way === 'press' && !now.round
    $('.marks').hidden = !shown
    $('.cut').hidden = Boolean(prints) && now.way === 'sheet'
    if (shown) Object.assign($('.marks').style, Object.fromEntries((now.window ?? [0, 0, 1, 1]).map((side, n) => [['left', 'top', 'width', 'height'][n], `${side * 100}%`])))
    frame.classList.toggle('round', Boolean(now.round))
  }

  const put = ([left, top, wide, high]) => Object.assign(frame.style, { left: `${left * 100}%`, top: `${top * 100}%`, width: `${wide * 100}%`, height: `${high * 100}%` })
  const choose = place => { const wanted = $(`[value="${place}"]`); if (wanted) wanted.checked = true }

  function sentences() {
    const { kind, size, unit, soft, set_anew: anew, printed, lettered } = now
    if (!size) return [now.pixels && `${now.pixels.join(' × ')} px, ${now.format}${say('saving.stop')}`, say(kind === 'layers' && now.colours ? 'saving.layers_colours' : kind === 'layers' && now.apart ? 'saving.layers_apart' : `saving.${kind}`)].filter(Boolean)
    const sides = size.map(number).join(' × ')
    return [
      prints ? say(`saving.gets.${now.way}`, { size: prints.measured(now)[0], inches: prints.measured(now)[1] }) : `${sides} ${unit}${unit === 'mm' ? say('saving.bleed') : say('saving.stop')}`,
      soft && (unit === 'mm' ? say('saving.soft_paper', { far: number(now.clear_m) }) : say('saving.soft_screen')),
      soft && unit === 'mm' && lettered && say('saving.sharp_words'), !soft && say('saving.sharp'), anew && say('saving.set_anew'), anew && now.left < 0.98 && say('saving.left', { share: number(now.left * 100) }), printed && say('saving.printed')
    ].filter(Boolean)
  }

  function tile({ id, kind, wide, high }) {
    const shape = element('i', { className: kind })
    shape.style.aspectRatio = wide ? `${wide} / ${high}` : String(ratio)
    if (kind === 'paper') shape.style.height = `${{ a4: 58, a3: 76 }[id] ?? 96}%`
    shape.classList.toggle('lying', wide ? wide > high : ratio > 1)
    return choice(element('input', { type: 'radio', name: 'place', value: id, onchange: event => { mine(event, hands); turn(id) } }), element('span', { className: 'shape' }, shape), element('span', {}, say(`export.place.${id}`)))
  }

  function kept(file = '') {
    $('.kept').textContent = file && say('saving.kept', { name: file.split(/[\\/]/).at(-1) })
    $('#reveal').hidden = !file
    $('.away span').textContent = say(file ? 'desk.close' : 'desk.never_mind')
    $('#reveal').onclick = () => reveal(file)
  }

  view.addEventListener('pointerdown', event => {
    if (!view.classList.contains('free') || event.button) return
    view.setPointerCapture(event.pointerId)
    const box = (now.window ? frame : image).getBoundingClientRect(), begun = [...now.at], from = [event.clientX, event.clientY], first = now.window && [...now.window]
    let at = begun
    const move = event => {
      const gone = [(event.clientX - from[0]) / box.width, (event.clientY - from[1]) / box.height]
      at = begun.map((start, side) => now.room[side] > 0.01 ? between(start + (first ? 1 : -1) * gone[side] / now.room[side]) : start)
      if (first) {
        const window = [0, 1, 2, 3].map(n => n < 2 ? first[n] + (at[n] - begun[n]) * now.room[n] * first[n + 2] : first[n])
        put(window)
        now = { ...now, window }
        marks()
        prints?.show(now)
      }
      else image.style.translate = at.map((share, side) => `${(begun[side] - share) * now.room[side] * 100}%`).join(' ')
    }
    view.addEventListener('pointermove', move)
    view.addEventListener('lostpointercapture', async () => {
      view.removeEventListener('pointermove', move)
      if (at !== begun && at.some((share, side) => share !== begun[side])) await turn(now.place, at)
      image.style.translate = ''
    }, { once: true })
  })
  view.addEventListener('keydown', event => {
    const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!step || !view.classList.contains('free')) return
    event.preventDefault()
    turn(now.place, now.at.map((share, side) => between(share + step[side] * 0.05)))
  })
  $('#enlarge').onclick = async () => {
    $('#enlarge').disabled = true
    host.classList.add('busy')
    await enlarge(now.enlarge)
    host.classList.remove('busy')
    $('#enlarge').disabled = false
  }
  $('form').onsubmit = async event => {
    event.preventDefault()
    if (!now) return
    const said = $('.folder input').value.trim(), folder = said === short() ? now.folder : said
    $('#keep').disabled = true
    host.classList.add('busy')
    const done = await keep({ place: now.place, folder: folder === now.folder ? '' : folder })
    host.classList.remove('busy')
    $('#keep').disabled = false
    if (!done) return
    if (folder !== now.folder) Object.assign(now, { folder, folder_name: '' })
    if (now.fetches) await turn(now.place, now.at)
    kept(done.file)
  }
  // the whole path only for whoever touches it: a picture of the page is nobody's address
  const field = $('.folder input'), short = () => now.folder_name || (now.folder.split(/[\\/]/).filter(Boolean).at(-1) ?? now.folder)
  field.onfocus = () => { if (now && field.value === short()) field.value = now.folder }
  field.onblur = () => { if (now && field.value.trim() === now.folder) field.value = short() }
  image.src = picture
  turn('')
  return host
}
