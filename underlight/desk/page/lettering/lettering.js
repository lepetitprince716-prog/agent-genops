import { icon } from '../icons.js'
import { slim as ruler } from '../knobs/slim.js'
import { act, choice, heading, inTheirHand, look, penned } from '../tool/tool.js'
import { compose, retold, reworded, saying } from './compose.js'
import { show } from './draw.js'
import { HERE, HERE_VOICES, css, learn, load, measure, needed, stackOf, weightOf, writes } from './type.js'
import { ROLES, isTall, read, scriptOf, written } from './words.js'

const sheet = new URL('lettering.css', import.meta.url).href, knobs = new URL('../knobs/knobs.css', import.meta.url).href
const FIELDS = ['title', 'line', 'when', 'where']
/** Lengths are thousandths of the width. A size is told as people know it: in points on a sheet of A4. */
const POINTS = 0.595
const element = (tag, given = {}, ...inside) => {
  const made = Object.assign(document.createElement(tag), given)
  made.append(...inside)
  return made
}

/**
 * Words on a picture. Returns an element to put where the picture was.
 *
 * `take()` answers what the operation `take_letters` does, with `picture`, the address of the picture without words. No answer puts
 * everything away. Posters stand at once in a typeface of this computer. Only when the person asks for more of them, `fetchFonts(script, told)`
 * gets those of a script and tells the share that is here, and the ids of those that are; it answers false when they did not all come. `keep({ words, shown })` is called with the poster the person wants, `away()` when they want none. `name` is what this is called on the envelope.
 * `begun` holds what is not made yet: `had` from the last time, `keep(work)` whenever it changes.
 */
export function lettering({ language, take, fetchFonts, keep, away, name, say, size, begun = { had: null, keep() {} } }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    ${look}<link rel="stylesheet" href="${knobs}"><link rel="stylesheet" href="${sheet}">
    <form class="bench">
      <div class="slip"></div>
      <p class="told" role="status"></p>
      <div class="wall"></div>
      <div class="stage" hidden><div class="poster"></div></div>
      <div class="hand" hidden></div>
      <div class="foot"><button id="done" class="key"></button></div>
    </form>`
  const $ = id => root.querySelector(id)
  $('.bench').prepend(heading(name, () => { gone = true; away() }, say))
  penned(root)
  $('#done').before(act('quarters', say('lettering.back'), { id: 'back', hidden: true }), act('save', '', { id: 'faces', hidden: true }), act('pictures', say('lettering.more'), { id: 'more', hidden: true }))

  let scene = null, picture = '', cutout = '', voices = {}, faces = [], words = Object.fromEntries(ROLES.map(role => [role, ''])), found = [], ways = [], from = 0, one = null, base = null, before = null, byHand = false, voiceByHand = false, chosen = -1, gone = false, turn = 0, heard = () => {}
  const fetching = new Map()

  const fields = Object.fromEntries(FIELDS.map(role => {
    const field = element('textarea', { rows: 1, maxLength: 300, spellcheck: false, placeholder: say(`lettering.${role}`), className: role })
    field.setAttribute('aria-label', say(`lettering.${role}`))
    written_in(field, () => { words[role] = field.value.trim(); before = null; keepBegun(); arrange() })
    $('.slip').append(inTheirHand(field))
    return [role, field]
  }))

  /** Letters that are still being composed on the keyboard are not words yet. */
  function written_in(field, then) {
    field.oninput = event => { if (!event.isComposing) then() } // eslint-disable-line no-restricted-syntax -- an input event has no key
    field.addEventListener('compositionend', then)
  }

  const keepBegun = () => begun.keep(Object.values(words).some(Boolean) ? { words, one, before, byHand, voiceByHand } : null)

  const tell = (text, share) => {
    $('.told').textContent = text
    $('.told').style.setProperty('--share', share ?? 0)
    $('.told').classList.toggle('going', share !== undefined)
  }

  /** The first voices that are here can set the words. The others come later and add to what can be chosen. */
  function arrived(ids) {
    const fresh = faces.filter(face => !face.ready && ids.includes(face.id))
    if (!fresh.length) return
    for (const face of fresh) face.ready = true
    learn(fresh)
    if (one) return heard()
    if (!words.title) return
    if (found.length < 3 || found.every(({ voice }) => voice === HERE)) return void arrange()
    speaks(words, all()).then(ready => {
      if (!ready || one) return
      found = [...found, ...compose({ scene, words, voices, language, count: 9 }).filter(({ look, voice }) => !found.some(other => other.look === look && other.voice === voice))]
      $('#more').hidden = found.length < 4
    })
  }

  /** The typefaces for these words, loaded. False when this computer has none that can write them. */
  async function speaks(said, wanted, enough = 'some') {
    const text = Object.values(said).join(''), script = scriptOf(text, language), can = name => writes(name, script, text)
    offer(script)
    const speaking = can('plain') && wanted.filter(name => name !== HERE)[enough](can)
    const own = await Promise.all(needed(said, [HERE], language).map(load)).then(() => true, () => false)
    if (!speaking && (!own || enough === 'every' && !wanted.includes(HERE))) {
      tell(say('lettering.no_fonts'))
      return false
    }
    await Promise.all(needed(said, own ? wanted : wanted.filter(name => name !== HERE), language).map(load))
    return true
  }

  const absent = script => faces.filter(face => !face.ready && [script, 'latin', 'figures'].some(one => face.scripts.includes(one)))

  /** More typefaces are one press away and never come by themselves. */
  function offer(script) {
    const missing = absent(script), about = { size: size([...new Map(missing.map(({ file, bytes }) => [file, bytes])).values()].reduce((sum, bytes) => sum + bytes, 0)) }
    $('#faces').hidden = !missing.length || fetching.has(script)
    $('#faces span').textContent = say('lettering.more_fonts', about)
    $('#faces').onclick = async () => {
      const how = say('lettering.fonts', about)
      tell(how, 0)
      fetching.set(script, true)
      $('#faces').hidden = true
      const all = await fetchFonts(script, (share, here = []) => { tell(how, share); arrived(here) }).finally(() => fetching.delete(script))
      if (gone) return
      tell('')
      if (all) arrived(missing.map(face => face.id))
      offer(script)
    }
  }

  const all = () => Object.keys(voices).filter(name => voices[name].mood)

  /** Words can be written before the picture was read. They stand on it as soon as it was. */
  async function arrange() {
    if (!scene) return
    const mine = ++turn
    if (!words.title) { found = []; tell(say('lettering.first')); return lay() }
    if (!await speaks(words, all()) || mine !== turn || gone) return
    const script = scriptOf(Object.values(words).join(''), language), page = { scene, voices, language }
    if (!before && !ways.length && found.length && found[0].script !== script) ways = found.slice(from, from + 3)
    found = compose({ ...page, words, count: 9 })
    // the same words in another script keep the ways they stood in
    const kept = ways.map(way => saying(page, stackOf(way.voice, script).some(face => face.voice === way.voice) ? way : { ...way, voice: found[0]?.voice ?? HERE }, words)).filter(Boolean)
    if (kept.length) found = [...kept, ...found.filter(({ look, voice }) => !kept.some(way => way.look === look && way.voice === voice))]
    if (before) found = [before, ...found.filter(({ look, voice }) => look !== before.look || voice !== before.voice)]
    from = 0
    if (!fetching.size) tell(say(found.length ? 'lettering.pick' : 'lettering.too_long'))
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
    $('.stage').hidden = $('.hand').hidden = $('#back').hidden = !single
    $('#more').hidden = single || found.length < 4
    $('#done').textContent = say(single ? 'lettering.done' : 'lettering.first_one')
    $('#done').disabled = !single && !three.length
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

  /** Three in a row, all of one height, or a large one with the others beside or under it when a row would leave most of the height empty. */
  function seat() {
    const wall = $('.wall'), frames = [...wall.querySelectorAll('.card .frame')]
    wall.classList.remove('led', 'under')
    if (!frames.length || !wall.clientWidth) return
    const [wide, high] = [wall.clientWidth, wall.clientHeight - 12], ratios = frames.map(frame => Number(frame.style.getPropertyValue('--ratio')))
    const row = Math.min((wide - 20 * (frames.length - 1)) / ratios.reduce((sum, ratio) => sum + ratio), high)
    wall.style.setProperty('--row', `${row}px`)
    if (frames.length < 3) return
    const beside = Math.min(...ratios.slice(1)), equal = Math.min(high, (wide - 20 + 10 * beside) / (ratios[0] + beside / 2)), small = (equal - 20) / 2 * beside * (equal < high ? .85 : 1), led = Math.min(high, (wide - 20 - small) / ratios[0])
    const low = Math.min(...ratios.slice(1)), half = (Math.min(wide, (high - 20 + 10 / low) / (1 / ratios[0] + .5 / low)) - 20) / 2 * .85, under = Math.min(wide / ratios[0], high - 20 - half / low), below = under > led
    wall.classList.toggle('led', Math.max(led, under) > row * 1.3)
    wall.classList.toggle('under', below)
    wall.style.setProperty('--led', `${below ? under : led}px`)
    wall.style.setProperty('--half', `${below ? half : small}px`)
  }

  function pick(composition) {
    if (!fetching.size) tell('')
    one = structuredClone(composition)
    if (composition !== before) byHand = voiceByHand = false
    chosen = one.blocks.findIndex(block => block.role === 'title')
    lay()
    hold(chosen)
  }

  function stand() {
    keepBegun()
    const frame = drawn(one)
    $('.poster').replaceChildren(frame)
    frame.fit()
    frame.querySelectorAll('.letters').forEach((letters, number) => {
      letters.tabIndex = 0
      letters.setAttribute('role', 'button')
      letters.setAttribute('aria-label', one.blocks[number].words)
      letters.setAttribute('aria-pressed', number === chosen)
      if (number === chosen) letters.append(mark(letters, frame))
      letters.onpointerdown = event => grab(event, number, frame)
      letters.onfocus = () => { if (number !== chosen) hold(number) }
      letters.onkeydown = event => {
        const way = { ArrowLeft: [-4, 0], ArrowRight: [4, 0], ArrowUp: [0, -4], ArrowDown: [0, 4] }[event.key]
        if (!way) return
        event.preventDefault()
        move(number, ...way.map(step => step * (event.shiftKey ? 5 : 1)))
        stand()
        clear(number)
        placed()
        stand()
        $('.poster').querySelector(`[data-number="${number}"]`).focus()
      }
    })
  }

  /** A yellow line round the block that is held. The letters stay in their own colour on the picture. */
  function mark(letters, frame) {
    const zoom = frame.clientWidth / one.canvas[0] || 1, box = frame.getBoundingClientRect(), lines = [...letters.children].map(line => line.getBoundingClientRect())
    const left = Math.min(...lines.map(line => line.left)), right = Math.max(...lines.map(line => line.right)), block = one.blocks[Number(letters.dataset.number)]
    // a line box is not where the ink stands
    const inks = block.way === 'across' ? block.rows.map(row => ({ row, ink: measure(row.text, stackOf(block.voice, one.script), 'across', block.loud) })) : []
    const top = inks.length ? Math.min(...inks.map(({ row, ink }) => row.y - ink.up * row.size)) - 10 : (Math.min(...lines.map(line => line.top)) - box.top) / zoom - 2
    const bottom = inks.length ? Math.max(...inks.map(({ row, ink }) => row.y + ink.down * row.size)) + 10 : (Math.max(...lines.map(line => line.bottom)) - box.top) / zoom + 2
    const made = element('i', { className: 'mark' })
    Object.assign(made.style, { left: `${(left - box.left) / zoom - 8}px`, top: `${top}px`, width: `${(right - left) / zoom + 16}px`, height: `${bottom - top}px` })
    made.style.setProperty('--zoom', zoom)
    return made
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
      if (moved) { clear(number); placed(); stand() }
      if (!moved) { const typed = $('.hand textarea'); typed?.focus({ preventScroll: true }); typed?.select() }
    }
  }

  const biggest = block => Math.max(...block.rows.map(row => row.size), 0)

  function resized(block, wanted) {
    const share = wanted / biggest(block), first = block.rows[0]
    const middle = block.align === 'right' ? Math.max(...block.rows.map(row => row.x)) : first.x
    for (const row of block.rows) { row.size *= share; row.x = middle + (row.x - middle) * share; row.y = first.y + (row.y - first.y) * share }
  }

  /** From now on the lines stay where they are put. */
  function placed() {
    byHand = true
    settled()
  }

  /** What new words are set from. A line without words keeps the place it had. */
  function settled() {
    const old = base
    base = structuredClone(one)
    base.blocks = base.blocks.map(block => block.rows.length ? block : old?.blocks.find(other => other.role === block.role) ?? block)
  }

  /** Letters to show a typeface with: a whole word, or the first two of a script that has no gaps. A piece of a word would look like a mistake. */
  function sampleOf(title) {
    const letters = [...title.replace(/\s/g, '')].filter(letter => isTall(letter) && /\p{L}/u.test(letter)), said = title.split(/\s+/).filter(Boolean)
    if (isTall(title)) return letters.slice(0, letters.length > 4 ? 2 : 4).join('')
    return said.find(word => word.length > 1 && word.length < 9) ?? [...said[0] ?? ''].slice(0, 8).join('')
  }

  const titleOf = () => one.blocks.find(block => block.role === 'title')?.words ?? words.title

  function hold(number, focus = false) {
    chosen = number
    settled()
    const { role, words: said } = one.blocks[number]
    const at = () => one.blocks.findIndex(block => block.role === role)
    const typed = element('textarea', { value: said, rows: Math.min(4, said.split('\n').length), maxLength: 300, spellcheck: false })
    typed.setAttribute('aria-label', say(`lettering.${role}`))
    inTheirHand(typed)
    let latest = 0
    written_in(typed, async () => {
      const mine = ++latest
      words[role] = typed.value.trim()
      if (!await speaks(words, one ? [one.voice] : []) || mine !== latest || !one || at() !== chosen) return
      one = reworded({ scene, voices, language }, base, { number: base.blocks.findIndex(block => block.role === role), words: typed.value, byHand })
      chosen = at()
      typed.rows = Math.min(4, typed.value.split('\n').length)
      if (one.blocks[chosen].rows.length) sized()
      sampled()
      stand()
    })
    const scale = ruler({ name: say('lettering.size'), back: say('lettering.back_to_ours'), low: 9, high: 270, digits: 0, unit: 'pt', turned: value => { if (one.blocks[at()].rows.length) { resized(one.blocks[at()], value / POINTS); placed(); stand() } } })
    const sized = () => { const points = biggest(one.blocks[at()]) * POINTS; scale.set(points, points) }
    sized()
    const block = one.blocks[number]
    const inks = element('div', { className: block.inkByHand ? 'inks yours' : 'inks' }), known = [...new Set([block.ink, scene.inks.light, scene.inks.dark, ...scene.inks.own.map(own => own.ink)])].slice(0, 7)
    inks.setAttribute('role', 'group')
    inks.setAttribute('aria-label', say('lettering.ink'))
    const inkIt = (ink, drop) => { Object.assign(one.blocks[at()], { ink, inkByHand: true }); settled(); inks.classList.add('yours'); for (const other of inks.children) other.setAttribute('aria-pressed', other === drop); stand() }
    inks.append(...known.map(ink => {
      const drop = choice([], { class: 'swatch', onclick: () => inkIt(ink, drop) })
      drop.style.setProperty('--ink-here', ink)
      drop.setAttribute('aria-label', `${say('lettering.ink')} ${ink}`)
      drop.setAttribute('aria-pressed', ink === block.ink)
      return drop
    }), anyInk())
    function anyInk() {
      const well = element('input', { type: 'color', value: block.ink }), drop = element('label', { className: 'any', title: say('lettering.ink.any') })
      well.setAttribute('aria-label', say('lettering.ink.any'))
      well.addEventListener('input', () => inkIt(well.value, drop))
      drop.append(icon('plus'), well)
      return drop
    }
    const type = element('div', { className: 'type' })
    type.setAttribute('role', 'group')
    type.setAttribute('aria-label', say('lettering.voice'))
    const way = act('pen', '', { class: 'turn', onclick: () => turned(at()) })
    let shown = ''
    /** Every typeface is shown with the title's own letters, and only those that have them. */
    function sampled() {
      const sample = sampleOf(titleOf()), now = one.blocks[at()]
      way.querySelector('span').textContent = say(now.way === 'across' ? 'lettering.down' : 'lettering.across')
      way.hidden = !isTall(now.words) && now.way === 'across'
      const wanted = [sample, one.script, one.voice].join()
      if (wanted === shown) return
      shown = wanted
      type.classList.toggle('yours', voiceByHand)
      for (const face of needed(words, all(), language)) load(face).catch(() => {})
      const spoken = all().filter(name => writes(name, one.script, Object.values(words).join('')))
      type.replaceChildren(...spoken.map(name => {
        const stack = stackOf(name, one.script)
        const button = choice(sample, { yours: voiceByHand, onclick: () => voice(name) })
        Object.assign(button.style, { fontFamily: css(stack), fontWeight: weightOf(stack) })
        button.setAttribute('aria-label', say(`lettering.voice.${name}`))
        button.setAttribute('aria-pressed', name === one.voice)
        return button
      }))
    }
    sampled()
    heard = () => { shown = ''; sampled() }
    $('.hand').replaceChildren(element('label', { className: 'slip' }, typed), type, inks, scale.element, way)
    stand()
    if (focus) typed.focus({ preventScroll: true })
  }

  /** What our choice was stays grey. Yellow is only what the person took themselves. */
  async function voice(name) {
    const now = one, { role, words: said } = one.blocks[chosen]
    await Promise.all(needed(words, [name], language).map(load))
    if (one !== now) return
    one = reworded({ scene, voices, language }, one, { number: chosen, words: said, voice: name, byHand })
    voiceByHand = true
    hold(one.blocks.findIndex(block => block.role === role))
  }

  function turned(number) {
    const block = one.blocks[number], first = block.rows[0], [wide, high] = one.canvas
    if (!first) return
    const size = biggest(block), down = block.way === 'across'
    const placed = down ? { x: Math.min(wide - size, Math.max(size, first.x + size / 2)), y: Math.max(size * 0.3, first.y - size) } : { x: Math.min(wide * 0.9, first.x - size / 2), y: Math.min(high * 0.95, first.y + size) }
    one.blocks[number] = retold(one, { ...block, way: down ? 'down' : 'across', apart: undefined, rows: [{ ...first, ...placed, text: block.words }] }, block.words)
    byHand = true
    hold(number)
    aside(number)
  }

  /** Where the lines of every block lie, in thousandths. */
  function lying() {
    const zoom = one.canvas[0] / $('.poster .frame').clientWidth, whole = $('.poster .frame').getBoundingClientRect()
    return [...root.querySelectorAll('.poster .letters')].map((letters, number) => {
      const block = one.blocks[number]
      return [...letters.querySelectorAll('span')].filter(row => row.parentElement === letters).map((row, n) => {
        const { left, top, right, bottom } = row.getBoundingClientRect(), box = [left - whole.left, top - whole.top, right - whole.left, bottom - whole.top].map(side => side * zoom)
        if (block.way !== 'across') return box
        const { text, size, y } = block.rows[n], ink = measure(text, stackOf(block.voice, one.script), 'across', block.loud)
        return [box[0], y - ink.up * size, box[2], y + ink.down * size]
      })
    })
  }

  /** Words let go on other words slide to the nearest place beside them, and stay where they are when there is none. */
  function clear(number) {
    const boxes = lying(), mine = boxes[number], others = boxes.flatMap((rows, other) => other === number ? [] : rows), air = one.canvas[0] * 0.008, [wide, high] = one.canvas
    const free = ([x, y]) => mine.every(a => others.every(b => a[2] + x <= b[0] || a[0] + x >= b[2] || a[3] + y <= b[1] || a[1] + y >= b[3]))
    const inside = ([x, y]) => mine.every(a => a[0] + x >= 0 && a[2] + x <= wide && a[1] + y >= 0 && a[3] + y <= high)
    if (free([0, 0])) return
    const steps = mine.flatMap(a => others.flatMap(b => [[0, b[3] - a[1] + air], [0, b[1] - a[3] - air], [b[2] - a[0] + air, 0], [b[0] - a[2] - air, 0]]))
    const best = steps.filter(step => inside(step) && free(step)).sort((one, other) => Math.hypot(...one) - Math.hypot(...other))[0]
    if (best) move(number, ...best)
  }

  /** Words that were turned go where they lie on no others: where they are, or along the left or right edge. */
  function aside(number) {
    const air = one.canvas[0] * 0.04, boxes = lying(), mine = boxes[number], others = boxes.flatMap((rows, other) => other === number ? [] : rows)
    const covered = x => mine.reduce((sum, a) => others.reduce((sum, b) => sum + Math.max(0, Math.min(a[2] + x, b[2]) - Math.max(a[0] + x, b[0])) * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1])), sum), 0)
    const ways = [0, one.canvas[0] - air - Math.max(...mine.map(row => row[2])), air - Math.min(...mine.map(row => row[0]))]
    const best = ways.reduce((best, x) => covered(x) < covered(best) - 1 ? x : best)
    if (!best) return
    move(number, best, 0)
    placed()
    stand()
  }

  $('#back').onclick = () => { before = one.blocks.some(block => block.rows.length) ? one : null; one = null; keepBegun(); fill(); lay(); arrange() }
  $('#more').onclick = () => { ways = []; from = from + 3 < found.length ? from + 3 : 0; lay() }
  root.addEventListener('keydown', event => { if (event.key === 'Escape') one ? $('#back').click() : $('.away').click() })
  $('form').onsubmit = event => {
    event.preventDefault()
    if (!one) { const first = found[from]; return void (first && pick(first)) }
    const blocks = one.blocks.filter(block => block.rows.length)
    if (blocks.length) keep({ words: written(words), shown: [{ ...one, blocks }] })
  }

  const fill = () => { for (const role of FIELDS) fields[role].value = words[role] }

  async function begin() {
    const { had } = begun
    if (had) words = { ...had.words }
    fill()
    const answer = await take()
    if (gone) return
    if (!answer) return away()
    ;({ scene, picture, cutout, faces } = answer)
    voices = { ...answer.voices, ...HERE_VOICES }
    learn(faces.filter(face => face.ready))
    const { poster, wrote } = answer, wroteOn = FIELDS.some(role => fields[role].value !== (had?.words[role] ?? ''))
    if (had && !wroteOn) {
      const chosen = had.one ?? had.before
      if (!chosen || !await speaks(words, [...new Set(chosen.blocks.map(block => block.voice))], 'every')) return arrange()
      before = chosen
      ;({ byHand, voiceByHand } = had)
      found = [before]
      return had.one ? pick(before) : arrange()
    }
    if ((poster || wrote) && !wroteOn) {
      words = read(poster?.words ?? wrote)
      fill()
    }
    if (wroteOn || !poster?.shown.length) {
      await arrange()
      return void (root.activeElement ?? fields.title).focus({ preventScroll: true })
    }
    lay()
    // letters measured before their typeface is here would keep the wrong height
    if (!await speaks(words, [...new Set(poster.shown.flatMap(shown => shown.blocks.map(block => block.voice)))], 'every')) return arrange()
    found = poster.shown
    poster.shown.length > 1 ? lay() : pick(poster.shown[0])
  }
  new ResizeObserver(seat).observe($('.wall'))
  begin()
  return host
}
