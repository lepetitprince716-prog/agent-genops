import { coloursOf, isColourful } from './palette.js'

const SHOWN = 9, MINE = 6

/**
 * The second picture beside a drawing: a place to lay it, its colours under it, and the button that hands them over.
 *
 * `chosen` is `{ ref, address }` or null, `mine` the pictures on the desk as `{ ref, address, title }`, `lay(file)` answers `{ ref, address }`,
 * `chose(one)` keeps the choice, `go(ref, ground)` colours the drawing; `ground` leaves a painted background on its empty paper. `done` when the drawing has its colours already.
 */
export function beside({ chosen, mine, lay, chose, go, away, done, ground = false, say, told }) {
  const element = document.createElement('section')
  element.className = 'beside'
  element.innerHTML = `
    <h3></h3>
    <button type="button" class="place" tabindex="0"><img alt="" hidden><span></span></button>
    <input type="file" accept="image/*" hidden>
    <div class="drops" role="img"></div>
    <div class="mine" role="group"></div>
    <label class="ground" hidden><input type="checkbox"><span></span></label>
    <button type="button" class="go" disabled></button>
    <button type="button" class="back"></button>`
  const $ = id => element.querySelector(id)
  const image = $('img'), place = $('.place'), file = $('input[type=file]'), button = $('.go'), painted = $('.ground input')
  let now = null, open = false
  $('h3').textContent = say('colours.like.title')
  place.querySelector('span').textContent = say('colours.like.place')
  Object.assign($('.back'), { textContent: say('colours.away'), hidden: done, onclick: away })
  button.textContent = say(done ? 'colours.like.again' : 'colours.like.go')
  $('.mine').setAttribute('aria-label', say('colours.like.mine'))
  $('.drops').setAttribute('aria-label', say('colours.chart'))
  $('.ground span').textContent = say('colours.like.ground')
  painted.checked = ground
  painted.onchange = () => may()
  offer()
  place.onclick = () => file.click()
  file.onchange = () => { bring(file.files[0]); file.value = '' }
  button.onclick = async () => {
    button.disabled = true
    await go(now.ref, painted.checked)
    if (element.isConnected) may()
  }

  async function offer() {
    for (const one of mine) {
      const small = Object.assign(new Image(), { src: one.address, alt: '' })
      if ($('.mine').children.length === MINE || !await small.decode().then(() => isColourful(small)).catch(() => false)) continue
      const tile = document.createElement('button')
      Object.assign(tile, { type: 'button', title: one.title, ariaLabel: one.title, onclick: () => show(one, true) })
      tile.append(small)
      tile.dataset.ref = one.ref
      tile.setAttribute('aria-pressed', one.ref === now?.ref)
      $('.mine').append(tile)
    }
  }

  const may = () => {
    button.disabled = !open || !now
    button.hidden = done && (!now || now.ref === chosen?.ref && painted.checked === ground)
    $('.ground').hidden = !now
  }

  async function show(one, fresh) {
    const found = await fetch(one.address).then(answer => answer.blob()).then(coloursOf).catch(() => null)
    if (!found?.length) return told('colours.no_picture')
    now = one
    told('')
    image.src = one.address
    image.hidden = false
    place.classList.add('full')
    place.setAttribute('aria-label', say('colours.like.other'))
    for (const tile of $('.mine').children) tile.setAttribute('aria-pressed', tile.dataset.ref === one.ref)
    $('.drops').replaceChildren(...found.slice(0, SHOWN).map(colour => {
      const drop = document.createElement('i')
      drop.style.background = colour
      return drop
    }))
    if (fresh) chose(one)
    may()
  }

  async function bring(given) {
    if (!given) return true
    const one = await lay(given)
    if (one) await show(one, true)
    else told('colours.no_picture')
    return true
  }

  if (chosen) show(chosen, false)
  may()
  return { element, bring, ready() { open = true; may() } }
}
