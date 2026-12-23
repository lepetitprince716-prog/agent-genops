import { ruled, sign, drawn } from './pencil.js'
import { finer, laid, plain, same, strip, within } from './places.js'
import { button, el, field, scale } from './ruler.js'

const CLOSEST = 5, MOVED = 5

/** Five values as one strip: every band is the same place of its picture, under its own part of the ruler. Pulling moves all of them, the wheel enlarges them, a touch takes one. */
export function hang(door, version) {
  const { say } = door
  const title = el('h2', 'knob-five-title'), away = button('knob-five-away', () => door.closeFive(version), sign('back'), say('knobs.put_away'))
  const top = el('div', 'knob-five-top'), bands = el('div', 'knob-bands'), hung = el('div', 'knob-strip', top, bands)
  const range = el('div', 'knob-range'), use = button('knob-use', () => go()), foot = el('div', 'knob-five-foot', range, use)
  const element = el('div', 'knob-five-up', el('div', 'knob-five-head', title, away), hung, foot)
  let its = null, value, touched = false, again = null, view = { x: .5, y: .5, zoom: 1 }, looked = false, lay = null, line = null, number = null, prints = [], best = null, known = '', wide = 0

  const isNumber = () => its.knob.kind === 'number'
  const wordOf = one => its.knob.words?.[one] ?? plain(one)
  const shown = () => its.pictures.filter(one => one.src || its.drawing)

  function choose(one, settle = true) {
    value = one
    touched = true
    if (line && settle) line.show(one, its.value)
    mark()
  }

  function build() {
    wide = bands.offsetWidth
    if (!wide) return
    const pictures = shown(), values = pictures.map(one => one.value), numbers = isNumber() && values.length > 1
    if (!values.some(one => same(one, value)) && !touched) value = values.find(one => same(one, its.value)) ?? values[Math.floor(values.length / 2)]
    lay = strip(numbers ? values : values.map((_, place) => place), wide, numbers ? { low: Math.min(its.knob.low, values[0]), high: Math.max(its.knob.high, values.at(-1)) } : {})
    top.replaceChildren()
    prints = pictures.map((one, place) => {
      const { left, wide, at } = lay.bands[place], inside = el('div', 'knob-print'), band = button('knob-band', () => {}, inside)
      band.style.cssText = `left:${left.toFixed(1)}px;width:${(wide + .5).toFixed(1)}px`
      band.ariaLabel = `${its.knob.name} ${wordOf(one.value)}`
      band.addEventListener('keydown', event => { if (event.key === 'Enter' || event.key === ' ') event.preventDefault(), choose(one.value) })
      const word = one.value === its.knob.tested || same(one.value, its.knob.tested) ? say('knobs.tested.word') : same(one.value, its.value) ? say('knobs.now') : ''
      const label = button('knob-label', () => choose(one.value), el('span', '', wordOf(one.value)), word && el('small', '', word))
      label.style.left = `${at.toFixed(1)}px`
      if (!numbers) label.style.maxWidth = `${wide - 8}px`
      top.append(label)
      return { ...one, place, band, inside, label, at, left, wide }
    })
    bands.replaceChildren(...prints.map(one => one.band))
    line = number = best = null
    if (numbers) {
      const { tested } = its.knob
      if (tested > lay.low && tested < lay.high && !values.some(one => same(one, tested))) best = el('span', 'knob-label knob-best', say('knobs.tested', { value: plain(tested) })), best.style.left = `${lay.x(tested).toFixed(1)}px`, top.append(best)
      const knob = { ...its.knob, low: lay.low, high: lay.high }
      line = scale({ knob, places: lay, moved(one) { value = one; touched = true; mark() }, rested() {} })
      number = field({ knob, typed: one => choose(one), nudge: line.nudge, name: 'knob-value knob-over', says: plain })
      line.element.style.cssText = `left:${lay.from.toFixed(1)}px;width:${(lay.to - lay.from).toFixed(1)}px`
      top.append(line.element, number.element)
      line.draw()
      line.show(value, its.value)
    }
    ends()
    pictureIt()
    mark()
  }

  /** From and to can be written over: five finer ones between them. */
  function ends() {
    range.hidden = !isNumber() || its.drawing
    if (range.hidden || document.activeElement?.closest?.('.knob-range') === range) return
    const values = shown().map(one => one.value), limits = [values[0], values.at(-1)]
    const fields = limits.map((limit, place) => {
      const one = field({ knob: { ...its.knob, name: say(place ? 'knobs.to' : 'knobs.from') }, name: 'knob-number', says: plain, typed(typed) { limits[place] = typed; again = limits; mark() } })
      one.write(limit)
      return one.element
    })
    again = null
    range.replaceChildren(say('knobs.from'), fields[0], say('knobs.to'), fields[1])
  }

  function pictureIt() {
    for (const one of prints) {
      const src = one.src ?? one.preview, is = `${src ?? ''} ${Boolean(one.src)} ${one.drawing}`
      if (one.is !== is) {
        one.is = is
        const before = one.inside.querySelector('img'), image = src && el('img')
        if (image) image.src = src, image.alt = '', image.draggable = false, image.className = one.src ? 'knob-comes' : 'knob-soft'
        const parts = [image]
        if (one.drawing) parts.push(runOf(one), button('knob-halt', event => { event.stopPropagation(); door.stop() }, say('desk.stop')))
        // the coming picture lies on the one before until it can be seen
        if (before && image && !image.complete) image.addEventListener('load', () => before.remove(), { once: true }), one.inside.replaceChildren(before, ...parts.filter(Boolean))
        else one.inside.replaceChildren(...parts.filter(Boolean))
      }
      const run = one.inside.querySelector('.knob-run')
      if (run) run.style.clipPath = `inset(-6px ${((1 - (one.share ?? 0)) * 100).toFixed(1)}% -6px 0)`
    }
    lie()
  }
  const runOf = ({ wide }) => { const run = el('div', 'knob-run'); run.append(drawn(`<path d="${ruled(4, wide - 4, 5, { width: 8, shake: .9, seed: 21 })}" fill="var(--knob-run, #2F6FE0)"/>`)); return run }

  function lie() {
    const high = bands.offsetHeight
    if (!high) return
    for (const one of prints) for (const image of one.inside.querySelectorAll('img')) {
      const place = laid({ wide: one.wide, high, ratio: its.ratio, zoom: view.zoom, x: view.x, y: view.y })
      image.style.cssText = `width:${place.width.toFixed(1)}px;height:${place.height.toFixed(1)}px;transform:translate(${place.left.toFixed(1)}px, ${place.top.toFixed(1)}px)`
    }
  }

  function mark() {
    const chosen = prints.find(one => same(one.value, value)), free = (one, other) => { const [its, theirs] = [one, other].map(part => part.getBoundingClientRect()); return its.right + 8 < theirs.left || theirs.right + 8 < its.left }
    element.classList.toggle('knob-held', touched && (!chosen || !same(value, its.value)))
    number?.write(value)
    for (const one of prints) {
      one.band.classList.toggle('knob-is', one === chosen)
      const over = line && Math.abs(one.at - lay.x(value)) < number.element.offsetWidth / 2 + one.label.firstChild.offsetWidth / 2 + 6
      one.label.classList.toggle('knob-hides', Boolean(over))
      one.label.classList.toggle('knob-chosen', !line && one === chosen)
      // what the number stands for stays beside it
      one.label.classList.toggle('knob-beside', Boolean(over) && one === chosen)
      if (over) one.label.style.setProperty('--aside', `${((number.element.offsetWidth - one.label.firstChild.offsetWidth) / 2).toFixed(1)}px`)
      else one.label.style.removeProperty('--aside')
    }
    if (number) {
      const half = number.element.offsetWidth / 2
      number.element.style.transform = `translateX(${(within(lay.x(value), half, wide - half) - half).toFixed(1)}px)`
    }
    if (best) {
      // where its word finds no room the mark goes too, or nobody would know what it means
      const isAlone = [number.element, ...prints.flatMap(one => [...one.label.children])].every(part => free(best, part))
      best.classList.toggle('knob-hides', !isAlone)
      line.element.classList.toggle('knob-nameless', !isAlone)
    }
    use.textContent = again ? say('knobs.draw_five') : say(chosen ? 'knobs.use' : 'knobs.draw', { value: wordOf(value) })
    use.disabled = !again && Boolean(chosen) && !chosen.src
  }

  function go() {
    if (again) return door.tryFive(its.knob.id, its.knob.style, finer(...again, its.knob))
    const chosen = prints.find(one => same(one.value, value))
    if (!chosen) return door.drawWith(version, its.knob, value)
    return same(value, its.value) && !('number' in chosen && its.knob.id === 'seed') ? door.closeFive(version) : door.pickOne(chosen.number, version)
  }

  /* one hand moves, two fingers or the wheel enlarge */
  const fingers = new Map()
  let start = null
  const between = () => { const [one, other] = [...fingers.values()]; return other ? Math.hypot(one[0] - other[0], one[1] - other[1]) : 0 }
  const begin = () => { const all = [...fingers.values()], box = bands.getBoundingClientRect(); start = { at: all[0], apart: between(), ...view, by: bands.offsetHeight / box.height, moved: start?.moved && all.length > 0 } }
  bands.addEventListener('pointerdown', event => {
    if (event.button || event.target.closest('.knob-halt')) return
    event.stopPropagation()
    bands.setPointerCapture(event.pointerId)
    if (!fingers.size) start = null
    fingers.set(event.pointerId, [event.clientX, event.clientY])
    begin()
  })
  bands.addEventListener('pointermove', event => {
    if (!fingers.has(event.pointerId)) return
    event.stopPropagation()
    fingers.set(event.pointerId, [event.clientX, event.clientY])
    const [at] = fingers.values(), right = at[0] - start.at[0], down = at[1] - start.at[1]
    if (Math.hypot(right, down) > MOVED || fingers.size > 1) start.moved = true
    if (!start.moved) return
    looked = true
    if (start.apart) view.zoom = within(start.zoom * between() / start.apart, 1, CLOSEST)
    turnTo(start.x - right * start.by / (bands.offsetHeight * view.zoom * its.ratio), start.y - down * start.by / (bands.offsetHeight * view.zoom))
  })
  const up = event => {
    if (!fingers.delete(event.pointerId)) return
    if (fingers.size) return begin()
    if (event.type !== 'pointerup' || start.moved) return
    const box = bands.getBoundingClientRect(), x = (event.clientX - box.left) / box.width * wide, one = prints.find(({ left, wide }) => x >= left && x < left + wide)
    if (one) choose(one.value)
  }
  for (const event of ['pointerup', 'pointercancel']) bands.addEventListener(event, up)
  bands.addEventListener('wheel', event => {
    event.preventDefault()
    event.stopPropagation()
    looked = true
    view.zoom = within(view.zoom * Math.exp(-within(event.deltaY, -120, 120) * .0016), 1, CLOSEST)
    turnTo(view.x, view.y)
  }, { passive: false })
  const turnTo = (x, y) => {
    // no further than the narrowest band can go, or the hand pulls and nothing moves
    const high = bands.offsetHeight * view.zoom, least = Math.min(...prints.map(one => one.wide)) / 2 / (high * its.ratio), edge = .5 / view.zoom
    view = { zoom: view.zoom, x: within(x, Math.min(.5, least), Math.max(.5, 1 - least)), y: within(y, edge, 1 - edge) }
    lie()
  }

  function show() {
    const now = door.five(version)
    if (!now?.knob) return
    its = now
    title.textContent = [its.knob.name, its.knob.title].filter(Boolean).join(' ')
    if (!looked && its.look) view = { ...view, ...its.look }
    hung.style.setProperty('--ratio', its.ratio)
    const key = JSON.stringify([its.knob, shown().map(one => one.value), its.drawing, its.value, bands.offsetWidth])
    if (key !== known) known = key, build()
    else prints.forEach((one, place) => Object.assign(one, { src: undefined, preview: undefined, share: undefined }, shown()[place])), pictureIt(), mark()
  }
  element.addEventListener('keydown', event => { if (event.key === 'Escape' && !event.target.matches('input')) event.preventDefault(), event.stopPropagation(), door.closeFive(version) })
  new ResizeObserver(() => { if (its && bands.offsetWidth !== wide) known = '', show(); else if (its) lie() }).observe(bands)
  door.heed(show)
  return element
}
