import { ruler } from '../lamp/ruler.js'
import { compose, retold } from './compose.js'
import { show } from './draw.js'
import { css, learn, load, needed, stackOf, weightOf } from './type.js'
import { ROLES, isTall, read, scriptOf, written } from './words.js'

const sheet = new URL('lettering.css', import.meta.url).href
const FIELDS = ['title', 'line', 'when', 'where']
const element = (tag, given = {}, ...inside) => {
  const made = Object.assign(document.createElement(tag), given)
  made.append(...inside)
  return made
}

/**
 * Words on a picture. Returns an element to put where the picture was.
 *
 * `take()` answers what the operation `take_letters` does, with `picture`, the address of the picture without words. No answer puts
 * everything away. `fetchFonts(script, told)` gets the typefaces of a script and tells the share that is here; it answers false when
 * they did not come. `keep({ words, shown })` is called with the poster the person wants, `away()` when they want none.
 */
export function lettering({ language, take, fetchFonts, keep, away, say, size }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <link rel="stylesheet" href="${sheet}">
    <form class="bench">
      <div class="slip"></div>
      <p class="told" role="status"></p>
      <div class="wall"></div>
      <div class="stage" hidden><div class="poster"></div></div>
      <div class="hand" hidden></div>
      <div class="last"><button type="button" id="away"></button><button type="button" id="back" hidden></button><button type="button" id="more" hidden></button><button id="done" hidden></button></div>
    </form>`
  const $ = id => root.querySelector(id)
  for (const id of ['away', 'back', 'more', 'done']) $(`#${id}`).textContent = say(`lettering.${id}`)

  let scene = null, picture = '', cutout = '', voices = {}, faces = [], words = Object.fromEntries(ROLES.map(role => [role, ''])), found = [], from = 0, one = null, chosen = -1, gone = false, turn = 0
  const fetching = new Map(), touched = new Set()

  const fields = Object.fromEntries(FIELDS.map(role => {
    const field = element('textarea', { rows: 1, maxLength: 300, placeholder: say(`lettering.${role}`), className: role })
    field.setAttribute('aria-label', say(`lettering.${role}`))
    field.oninput = () => { words[role] = field.value.trim(); arrange() }
    $('.slip').append(field)
    return [role, field]
  }))

  const tell = (text, share) => {
    $('.told').textContent = text
    $('.told').style.setProperty('--share', share ?? 0)
    $('.told').classList.toggle('going', share !== undefined)
  }

  /** The typefaces for these words, loaded. False while they are still on their way. */
  async function speaks(said, wanted) {
    const script = scriptOf(Object.values(said).join(''), language)
    const absent = () => faces.filter(face => !face.ready && (face.scripts.includes(script) || face.scripts.includes('latin')))
    const missing = absent()
    if (missing.length) {
      const bytes = missing.reduce((sum, face) => sum + face.bytes, 0)
      const about = say('lettering.fonts', { size: size(bytes) })
      tell(about, 0)
      if (!fetching.has(script)) fetching.set(script, fetchFonts(script, share => tell(about, share)).finally(() => fetching.delete(script)))
      if (!await fetching.get(script)) return tell('') ?? false
      for (const face of missing) face.ready = true
      learn(faces.filter(face => face.ready))
      tell('')
    }
    await Promise.all(needed(said, wanted, language).map(load))
    return true
  }

  const all = () => Object.keys(voices).filter(name => voices[name].mood)

  async function arrange() {
    const mine = ++turn
    if (!words.title) { found = []; tell(say('lettering.first')); return lay() }
    if (!await speaks(words, all()) || mine !== turn || gone) return
    found = compose({ scene, words, voices, language, count: 9 })
    from = 0
    tell(found.length ? '' : say('lettering.too_long'))
    lay()
  }

  /** A poster at whatever width it gets. */
  function drawn(composition) {
    const [wide, high] = composition.canvas
    const place = element('div', { className: 'letters-place' })
    show(place, composition)
    if (cutout) for (const letters of place.querySelectorAll('[data-behind]')) letters.style.mask = `url("${cutout}") ${composition.at[0]}px ${composition.at[1]}px / 1000px ${composition.tall}px no-repeat`
    const image = element('img', { src: picture, alt: '', draggable: false })
    Object.assign(image.style, { left: `${composition.at[0] / wide * 100}%`, top: `${composition.at[1] / high * 100}%`, width: `${100000 / wide}%` })
    const frame = element('div', { className: 'frame' }, image, place)
    frame.style.aspectRatio = `${wide} / ${high}`
    frame.style.setProperty('--ratio', wide / high)
    frame.style.background = composition.paper || 'none'
    frame.fit = () => { place.style.transform = `scale(${frame.clientWidth / wide})` }
    new ResizeObserver(frame.fit).observe(frame)
    return frame
  }

  function lay() {
    const three = found.slice(from, from + 3)
    const single = one !== null
    $('.slip').hidden = $('.wall').hidden = single
    $('.stage').hidden = $('.hand').hidden = $('#back').hidden = $('#done').hidden = !single
    $('#more').hidden = single || found.length < 4
    if (single) return stand()
    const bare = { canvas: [1000, scene.tall], at: [0, 0], tall: scene.tall, paper: '', blocks: [] }
    $('.wall').replaceChildren(...(three.length ? three : [bare]).map((composition, place) => {
      if (!composition.look) return drawn(composition)
      const card = element('button', { type: 'button', className: 'card', onclick: () => pick(composition) }, drawn(composition))
      card.setAttribute('aria-label', say('lettering.take', { number: from + place + 1 }))
      return card
    }))
    $('.wall').style.setProperty('--count', three.length || 1)
    seat()
  }

  /** Three in a row, or a large one with the others beside it when a row would leave most of the height empty. */
  function seat() {
    const wall = $('.wall'), frames = [...wall.querySelectorAll('.card .frame')]
    if (frames.length < 3 || !wall.clientWidth) return wall.classList.remove('led')
    const [wide, high] = [wall.clientWidth, wall.clientHeight - 12], ratios = frames.map(frame => Number(frame.style.getPropertyValue('--ratio'))), beside = Math.max(...ratios.slice(1))
    const row = Math.min((wide - 40) / 3 / Math.max(...ratios), high), led = Math.min(high, (wide - 20 + 10 * beside) / (ratios[0] + beside / 2))
    wall.classList.toggle('led', wide > 480 && led > row * 1.3)
    wall.style.setProperty('--led', `${led}px`)
  }

  function pick(composition) {
    one = structuredClone(composition)
    touched.clear()
    chosen = one.blocks.findIndex(block => block.role === 'title')
    lay()
    hold(chosen)
  }

  function stand() {
    const frame = drawn(one)
    $('.poster').replaceChildren(frame)
    frame.fit()
    frame.querySelectorAll('.letters').forEach((letters, number) => {
      letters.tabIndex = 0
      letters.setAttribute('role', 'button')
      letters.setAttribute('aria-label', one.blocks[number].words)
      letters.setAttribute('aria-pressed', number === chosen)
      if (number === chosen) letters.append(...marks(letters, frame))
      letters.onpointerdown = event => grab(event, number, frame)
      letters.onfocus = () => { if (number !== chosen) hold(number) }
      letters.onkeydown = event => {
        const way = { ArrowLeft: [-4, 0], ArrowRight: [4, 0], ArrowUp: [0, -4], ArrowDown: [0, 4] }[event.key]
        if (!way) return
        event.preventDefault()
        move(number, ...way.map(step => step * (event.shiftKey ? 5 : 1)))
        stand()
        $('.poster').querySelector(`[data-number="${number}"]`).focus()
      }
    })
  }

  /** A stroke of the yellow marker behind the line that is held. */
  function marks(letters, frame) {
    const zoom = frame.clientWidth / one.canvas[0] || 1, box = frame.getBoundingClientRect()
    return [...letters.children].map(line => {
      const { left, top, width, height } = line.getBoundingClientRect()
      const mark = element('i', { className: 'mark' })
      Object.assign(mark.style, { left: `${(left - box.left) / zoom - 8}px`, top: `${(top - box.top) / zoom - 2}px`, width: `${width / zoom + 16}px`, height: `${height / zoom + 4}px` })
      return mark
    })
  }

  function move(number, x, y) {
    const block = one.blocks[number], [wide, high] = one.canvas
    const at = block.rows.map(row => [row.x, row.y])
    const within = (step, places, most) => Math.min(most - Math.min(...places), Math.max(-Math.max(...places), step))
    const [dx, dy] = [within(x, at.map(([left]) => left), wide), within(y, at.map(([, top]) => top), high)]
    for (const row of block.rows) { row.x += dx; row.y += dy }
  }

  function grab(event, number, frame) {
    if (event.button) return
    event.preventDefault()
    const zoom = one.canvas[0] / frame.clientWidth, start = [event.clientX, event.clientY], before = structuredClone(one.blocks[number].rows)
    // words may go as near to the edge as they are now, or to a finger's breadth from it, but never over it
    const rows = [...frame.querySelectorAll(`.letters[data-number="${number}"] > span`)].map(row => row.getBoundingClientRect()), whole = frame.getBoundingClientRect(), air = whole.width * 0.02
    const room = [['left', 'right'], ['top', 'bottom']].map(([low, high]) => [
      Math.min(0, whole[low] + air - Math.min(...rows.map(row => row[low]))), Math.max(0, whole[high] - air - Math.max(...rows.map(row => row[high])))])
    const inside = (gone, side) => Math.min(room[side][1], Math.max(room[side][0], gone)) * zoom
    if (number !== chosen) hold(number, false)
    let moved = false
    const stage = $('.stage')
    stage.setPointerCapture(event.pointerId)
    stage.onpointermove = ({ clientX, clientY }) => {
      if (!moved && Math.hypot(clientX - start[0], clientY - start[1]) < 4) return
      moved = true
      stage.classList.add('moving')
      one.blocks[number].rows = structuredClone(before)
      move(number, inside(clientX - start[0], 0), inside(clientY - start[1], 1))
      stand()
    }
    stage.onpointerup = stage.onpointercancel = () => {
      stage.onpointermove = stage.onpointerup = stage.onpointercancel = null
      stage.classList.remove('moving')
      if (!moved) { const typed = $('.hand textarea'); typed?.focus({ preventScroll: true }); typed?.select() }
    }
  }

  const biggest = block => Math.max(...block.rows.map(row => row.size), 0)

  function resized(block, wanted) {
    const share = wanted / biggest(block), first = block.rows[0]
    const middle = block.align === 'right' ? Math.max(...block.rows.map(row => row.x)) : first.x
    for (const row of block.rows) { row.size *= share; row.x = middle + (row.x - middle) * share; row.y = first.y + (row.y - first.y) * share }
  }

  function hold(number, focus = false) {
    chosen = number
    const block = one.blocks[number]
    const hand = $('.hand')
    const typed = element('textarea', { value: block.words, rows: Math.min(4, block.words.split('\n').length), maxLength: 300 })
    typed.setAttribute('aria-label', say(`lettering.${block.role}`))
    typed.oninput = async () => {
      const now = one
      words[block.role] = typed.value.trim()
      if (!await speaks(words, [now.voice]) || one !== now) return
      one.script = scriptOf(Object.values(words).join(''), language)
      one.blocks[number] = retold(one, one.blocks[number].rows.length ? one.blocks[number] : { ...one.blocks[number], rows: held }, typed.value)
      if (one.blocks[number].rows.length) held = one.blocks[number].rows
      typed.rows = Math.min(4, typed.value.split('\n').length)
      stand()
    }
    let held = block.rows
    const scale = ruler({ name: say('lettering.size'), back: say('lettering.back_to_ours'), low: 1.5, high: 45, turned: value => { if (one.blocks[number].rows.length) { resized(one.blocks[number], value * 10); held = one.blocks[number].rows; stand() } } })
    scale.set(biggest(block) / 10, biggest(block) / 10)
    const inks = element('div', { className: touched.has(`ink ${number}`) ? 'inks yours' : 'inks' }), known = [...new Set([block.ink, scene.inks.light, scene.inks.dark, ...scene.inks.own.map(own => own.ink)])].slice(0, 7)
    inks.setAttribute('role', 'group')
    inks.setAttribute('aria-label', say('lettering.ink'))
    inks.append(...known.map(ink => {
      const drop = element('button', { type: 'button', onclick: () => { one.blocks[number].ink = ink; touched.add(`ink ${number}`); inks.classList.add('yours'); for (const other of inks.children) other.setAttribute('aria-pressed', other === drop); stand() } })
      drop.style.setProperty('--ink-here', ink)
      drop.setAttribute('aria-label', `${say('lettering.ink')} ${ink}`)
      drop.setAttribute('aria-pressed', ink === block.ink)
      return drop
    }))
    const type = element('div', { className: touched.has('voice') ? 'type yours' : 'type' })
    type.setAttribute('role', 'group')
    type.setAttribute('aria-label', say('lettering.voice'))
    const sample = [...words.title.replace(/\s/g, '')].slice(0, isTall(words.title) ? 2 : 4).join('')
    const spoken = all().filter(name => stackOf(name, one.script).some(face => face.voice === name && face.scripts.includes(one.script)))
    type.append(...spoken.map(name => {
      const stack = stackOf(name, one.script)
      const button = element('button', { type: 'button', textContent: sample, onclick: () => voice(name) })
      Object.assign(button.style, { fontFamily: css(stack), fontWeight: weightOf(stack) })
      button.setAttribute('aria-label', say(`lettering.voice.${name}`))
      button.setAttribute('aria-pressed', name === one.voice)
      return button
    }))
    const way = element('button', { type: 'button', className: 'turn', textContent: say(block.way === 'across' ? 'lettering.down' : 'lettering.across'), onclick: () => turned(number) })
    hand.replaceChildren(typed, type, inks, scale.element, ...(isTall(block.words) || block.way !== 'across' ? [way] : []))
    stand()
    if (focus) typed.focus({ preventScroll: true })
  }

  /** What our choice was stays grey. Yellow is only what the person took themselves. */
  async function voice(name) {
    const now = one
    await Promise.all(needed(words, [name], language).map(load))
    if (one !== now) return
    for (const [number, block] of one.blocks.entries()) if (block.voice !== 'plain') one.blocks[number] = { ...retold(one, { ...block, voice: name }, block.words) }
    one.voice = name
    touched.add('voice')
    hold(chosen)
  }

  function turned(number) {
    const block = one.blocks[number], first = block.rows[0], [wide, high] = one.canvas
    if (!first) return
    const size = biggest(block), down = block.way === 'across'
    const placed = down ? { x: Math.min(wide - size, Math.max(size, first.x + size / 2)), y: Math.max(size * 0.3, first.y - size) } : { x: Math.min(wide * 0.9, first.x - size / 2), y: Math.min(high * 0.95, first.y + size) }
    one.blocks[number] = retold(one, { ...block, way: down ? 'down' : 'across', apart: undefined, rows: [{ ...first, ...placed, text: block.words }] }, block.words)
    hold(number)
    aside(number)
  }

  /** Words that were turned go where they lie on no others: where they are, or along the left or right edge. */
  function aside(number) {
    const zoom = one.canvas[0] / $('.poster .frame').clientWidth, air = one.canvas[0] * 0.04, whole = $('.poster .frame').getBoundingClientRect()
    const boxes = [...root.querySelectorAll('.poster .letters')].map(letters => [...letters.querySelectorAll('span')].filter(row => row.parentElement === letters).map(row => {
      const { left, top, right, bottom } = row.getBoundingClientRect()
      return [left - whole.left, top - whole.top, right - whole.left, bottom - whole.top].map(side => side * zoom)
    }))
    const mine = boxes[number], others = boxes.flatMap((rows, other) => other === number ? [] : rows)
    const covered = x => mine.reduce((sum, a) => others.reduce((sum, b) => sum + Math.max(0, Math.min(a[2] + x, b[2]) - Math.max(a[0] + x, b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1])), sum), 0)
    const ways = [0, one.canvas[0] - air - Math.max(...mine.map(row => row[2])), air - Math.min(...mine.map(row => row[0]))]
    const best = ways.reduce((best, x) => covered(x) < covered(best) - 1 ? x : best)
    if (!best) return
    move(number, best, 0)
    stand()
  }

  $('#away').onclick = () => { gone = true; away() }
  $('#back').onclick = () => { one = null; for (const role of FIELDS) fields[role].value = words[role]; lay(); arrange() }
  $('#more').onclick = () => { from = from + 3 < found.length ? from + 3 : 0; lay() }
  root.addEventListener('keydown', event => { if (event.key === 'Escape') one ? $('#back').click() : $('#away').click() })
  $('form').onsubmit = event => {
    event.preventDefault()
    if (!one) return
    const blocks = one.blocks.filter(block => block.rows.length)
    if (blocks.length) keep({ words: written(words), shown: [{ ...one, blocks }] })
  }

  async function begin() {
    const answer = await take()
    if (gone) return
    if (!answer) return away()
    ;({ scene, picture, cutout, voices, faces } = answer)
    learn(faces.filter(face => face.ready))
    const { poster } = answer
    if (poster) words = read(poster.words)
    for (const role of FIELDS) fields[role].value = words[role]
    if (!poster?.shown.length) { await arrange(); return void fields.title.focus({ preventScroll: true }) }
    lay()
    // letters measured before their typeface is here would keep the wrong height
    await speaks(words, all())
    found = poster.shown
    poster.shown.length > 1 ? lay() : pick(poster.shown[0])
  }
  new ResizeObserver(seat).observe($('.wall'))
  begin()
  return host
}
