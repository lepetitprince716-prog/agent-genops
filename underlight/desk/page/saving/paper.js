const NS = 'http://www.w3.org/2000/svg', INCH = 25.4
const DOOR = { wide: 900, high: 2050 }, EYE = 1520, ROOM = 2500, HAND = 190
const LARGE = 320
const element = (tag, given = {}, ...inside) => {
  const made = Object.assign(document.createElement(tag), given)
  made.append(...inside)
  return made
}

/**
 * What one wants to hold, how large, and who prints it. Returns the element with the choices and `scene`, the print in its true size beside a
 * door or a hand. `turn(place)` is called when something else is wanted, `show(seen)` takes what `show_save` answered.
 */
export function paper({ things, say, language, turn }) {
  const number = (value, digits = 1) => value.toLocaleString(language, { maximumFractionDigits: digits, useGrouping: false })
  let thing = things[0], place = thing.sizes[0].place, way = thing.ways[0], unit = 'cm', seen = null
  const kinds = element('div', { className: 'things', role: 'radiogroup', ariaLabel: say('saving.hold') })
  const sizes = element('div', { className: 'sizes', role: 'radiogroup', ariaLabel: say('saving.size') })
  const wide = side('wide'), high = side('high'), units = element('button', { type: 'button', textContent: unit, onclick: () => { unit = unit === 'cm' ? 'in' : 'cm'; units.textContent = unit; typed() } })
  const own = element('span', { className: 'own', hidden: true }, wide, ' × ', high, units)
  const ways = element('div', { className: 'ways', role: 'radiogroup', ariaLabel: say('saving.way') })
  const choices = element('div', { className: 'paper' }, kinds, element('div', { className: 'line' }, sizes, own, ways))
  const scene = element('div', { className: 'scene' }), room = document.createElementNS(NS, 'svg'), print = element('div', { className: 'print' }), hand = element('img', { className: 'hand', alt: '', src: new URL('hand.webp', import.meta.url).href })
  scene.append(room, print, hand)
  new ResizeObserver(place_).observe(scene)

  function side(name) {
    const field = element('input', { inputMode: 'decimal', maxLength: 5, ariaLabel: say(`saving.${name}`), oninput: typed })
    return field
  }

  const radio = (group, value, checked, act, ...inside) => element('label', {}, element('input', { type: 'radio', name: group, value, checked, onchange: act }), ...inside)
  const said = () => `${place}${way === 'press' ? '' : ` ${way}`}`
  const ask = () => turn(said())

  let waiting = 0
  function typed() {
    clearTimeout(waiting)
    waiting = setTimeout(() => {
      const sides = [wide, high].map(field => Number(field.value.replace(',', '.')))
      if (!sides.every(value => value > 0)) return
      place = `${sides.join('x')}${unit}`
      ask()
    }, 500)
  }

  const measure = ({ wide, high, round }, by = 10) => round ? `⌀ ${number(wide / by)}` : `${number(wide / by)} × ${number(high / by)}`
  /** A size known by a name says it. One in inches is written in inches. */
  const called = size => /in$/.test(size.place) ? `${measure(size, INCH)} in` : /\d(cm|mm)$/.test(size.place) ? `${measure(size)} cm` : size.place === 'postcard' ? `${measure(size)} cm` : size.place.replace(/_.*/, '').toUpperCase()

  function lay() {
    kinds.replaceChildren(...things.map(one => radio('thing', one.id, one === thing, () => { thing = one; place = one.sizes[0].place; way = one.ways[0]; own.hidden = true; lay(); ask() }, element('i', { className: one.id }), element('span', {}, say(`saving.thing.${one.id}`)))))
    sizes.replaceChildren(
      ...thing.sizes.map(size => radio('size', size.place, !own.hidden ? false : size.place === place, () => { place = size.place; own.hidden = true; ask() }, element('span', { title: `${measure(size)} cm, ${measure(size, INCH)} in` }, called(size)))),
      radio('size', 'own', !own.hidden, () => { own.hidden = false; const { size } = seen ?? {}; if (size && !wide.value) [wide.value, high.value] = size.map(value => String(Math.round(value / (unit === 'cm' ? 10 : INCH) * 10) / 10)); wide.focus() }, element('span', {}, say('saving.own')))
    )
    ways.hidden = thing.ways.length < 2
    ways.replaceChildren(...thing.ways.map(one => radio('way', one, one === way, () => { way = one; ask() }, element('span', {}, say(`saving.way.${one}`)))))
  }

  /** Everything in the scene lies where it would in millimetres, so that nothing is larger than it is. */
  function place_() {
    const box = scene.getBoundingClientRect()
    if (!seen?.size || !box.width) return
    const [across, tall] = seen.size, onWall = Math.max(across, tall) > LARGE && thing.id !== 'sheet'
    scene.classList.toggle('wall', onWall)
    hand.hidden = onWall
    room.toggleAttribute('hidden', !onWall)
    const each = onWall ? box.height / ROOM : Math.min(box.width / (across + 28 + HAND * 0.62 + 40), box.height / (Math.max(tall, HAND) + 50))
    const put = (what, left, top, wide, high) => Object.assign(what.style, { left: `${left}px`, top: `${top}px`, width: `${wide * each}px`, height: `${high * each}px` })
    if (onWall) {
      const span = box.width / each, door = Math.min(span * 0.06, 260) - (span < 1900 ? DOOR.wide * 0.62 : 0), free = door + DOOR.wide + 90
      doorway(span, door)
      put(print, (free + Math.max((span - free - across) / 2, 20)) * each, (ROOM - 150 - Math.max(EYE, tall / 2 + 700) - tall / 2) * each, across, tall)
    } else {
      const total = (across + 28 + HAND * 0.62) * each, left = (box.width - total) / 2, foot = box.height / 2 + Math.max(tall, HAND) * each / 2
      put(print, left, foot - tall * each, across, tall)
      put(hand, left + (across + 28) * each, foot - HAND * each, HAND * 0.62, HAND)
    }
    const { window: part, picture_mm: inside, picture, round } = seen
    print.classList.toggle('round', Boolean(round))
    const [left, top, wide, high] = part ?? [0, 0, 1, 1]
    const inner = inside ? [(across - inside[0]) / 2 / across, (tall - inside[1]) / 2 / tall, inside[0] / across, inside[1] / tall] : [-left / wide, -top / high, 1 / wide, 1 / high]
    const image = print.firstChild ?? print.appendChild(element('img', { alt: '' }))
    if (image.src !== picture) image.src = picture
    ;['left', 'top', 'width', 'height'].forEach((name, n) => { image.style[name] = `${inner[n] * 100}%` })
    scene.setAttribute('aria-label', say(onWall ? 'saving.beside_door' : 'saving.beside_hand'))
    scene.setAttribute('role', 'img')
  }

  function doorway(span, left) {
    const floor = ROOM - 150
    room.setAttribute('viewBox', `0 0 ${span} ${ROOM}`)
    room.innerHTML = `
      <defs><radialGradient id="light" cx="62%" cy="26%" r="78%"><stop offset="0" stop-color="#FBFDFB"/><stop offset=".55" stop-color="#DDE8E4"/><stop offset="1" stop-color="#B4C6C2"/></radialGradient></defs>
      <rect width="${span}" height="${floor}" fill="url(#light)"/><rect y="${floor}" width="${span}" height="150" fill="#5E7276"/><rect y="${floor - 70}" width="${span}" height="70" fill="#F4F8F6"/>
      <rect x="${left - 70}" y="${floor - DOOR.high - 70}" width="${DOOR.wide + 140}" height="${DOOR.high + 70}" fill="#F4F8F6"/>
      <rect x="${left}" y="${floor - DOOR.high}" width="${DOOR.wide}" height="${DOOR.high}" fill="#8DA5A3"/>
      ${[[0.1, 0.42], [0.5, 0.9]].map(([from, to]) => `<rect x="${left + 130}" y="${floor - DOOR.high + from * DOOR.high - 60}" width="${DOOR.wide - 260}" height="${(to - from) * DOOR.high}" fill="#7F9896"/>`).join('')}
      <path d="M${left + DOOR.wide - 80} ${floor - 1010}h-105" stroke="#263A41" stroke-width="26" stroke-linecap="round"/>`
  }

  return {
    choices, scene, typed,
    /** Begins with what was printed last, or with the first of everything. */
    begin(last) {
      const [, size, by = 'press'] = /^(.*?)(?: (photo|sheet))?$/.exec(last)
      const was = things.find(one => one.ways.includes(by) && one.sizes.some(({ place }) => place === size))
      if (was) { thing = was; place = size; way = by }
      lay()
      ask()
    },
    show(told) { seen = told; place_() },
    /** The measures in both ways of measuring. */
    measured: ({ size, round }) => { const one = { wide: size[0], high: size[1], round }; return [`${measure(one)} cm`, `${number(size[0] / INCH)}${round ? '' : ` × ${number(size[1] / INCH)}`} in`] }
  }
}
