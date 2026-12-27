import { broughtTo, drawnWith, lacks } from './brought.js'
import { listRow, openList } from './list.js'
import { drawn, ringed, sign } from './pencil.js'
import { plain, same, worded } from './places.js'
import { button, el, field, ruler } from './ruler.js'
import { several } from './several.js'

const MOST = 5, LONG = 30, TOO_LONG = 180, SAYS = 5000, SHOWN = 3
const SIDES = ['width', 'height']
const NEARLY = 0.04
const SEED = { id: 'seed', low: 0, high: Number.MAX_SAFE_INTEGER, step: 1 }

/** The names a knob is turned and laid out by. */
const names = ({ id, kind, style, of }) => of ? [of] : kind === 'size' ? SIDES : style ? ['styles'] : [id]
const keyOf = ({ id, style = '' }) => `${id} ${style}`
/** A name in Latin letters keeps its distance from the characters behind it. */
const spaced = name => /\w$/.test(name) ? `${name} ` : name
const strengthOf = (styles, name) => Array.isArray(styles) ? styles.find(style => style.name === name)?.strength : undefined

/** Seconds as people say them. */
export const aboutTime = (say, seconds) => seconds < 90 ? say('desk.about.seconds', { count: seconds < 10 ? Math.round(seconds * 10) / 10 : Math.round(seconds) }) : say('desk.about.minutes', { count: Math.round(seconds / 60) })

/** Everything that can be turned on the sheet in front. What a door is stands in the README. */
export function panel(door) {
  const { say } = door
  const first = el('div', 'knob-extra'), rulers = el('div', 'knob-rulers'), extra = el('div', 'knob-extra'), shapes = el('div', 'knob-shapes-place'), sideRow = el('div', 'knob-sides'), sizeSays = el('div', 'knob-brought'), sizes = el('div', 'knob-sizes', shapes, sideRow, sizeSays), lists = el('div', 'knob-lists'), listsSay = el('div', 'knob-brought'), others = el('div', 'knob-others'), when = el('div', 'knob-when'), foot = el('div', 'knob-foot', when)
  const lamps = several({ door, pick, turn: (values, still) => door.turn(values, { still }), letGo: () => door.letGo() })
  const element = el('div', 'knob-panel', el('div', 'knob-sheet', lamps.element, first, rulers, extra, sizes, lists, listsSay, others, foot))
  const made = new Map()
  let known = '', now = {}, knobs = []

  /** How one value stands, whichever way it is kept. */
  function stands(knob) {
    const before = door.before()?.was ?? {}
    if (!knob.style) return { ...now[knob.id], drawn: now[knob.id]?.was, before: before[knob.id] }
    const its = now.styles ?? {}
    const [value, drawn, last] = [its.value, its.was, before.styles].map(styles => strengthOf(styles, knob.style))
    return { ...its, value, drawn, before: last }
  }
  const given = (knob, value) => knob.style ? { styles: now.styles.value.map(style => style.name === knob.style ? { ...style, strength: value } : style) } : { [knob.id]: value }
  const turn = (values, still = false) => { door.turn(values, { still }); if (!still) door.letGo() }
  const lies = knob => names(knob).some(name => now[name]?.outside) || now[knob.id]?.outside
  /** What a card has several of has its own place and always lies there. */
  const single = () => knobs.filter(knob => !knob.of)
  const outside = () => single().filter(knob => knob.id === 'seed' || (door.outside() ? lies(knob) : knob.usual))

  /** When only this value is different, the picture itself comes back. Else just the value. */
  const goBack = (knob, value) => Object.keys(door.before()?.was ?? {}).length === 1 ? door.putBefore() : turn(given(knob, value))

  function rulerOf(knob) {
    const key = keyOf(knob), told = JSON.stringify([knob, document.documentElement.lang]), its = made.get(key)
    if (its && (its.told === told || its.busy())) return its
    const one = ruler({
      knob, say, back: goBack, choose: knob.style && door.openStyles ? () => door.openStyles() : undefined,
      turned: (value, { still }) => door.turn(given(knob, value), { still }), letGo: () => door.letGo(), five: () => door.tryFive(knob.id, knob.style)
    })
    const new_ = { ...one, told }
    made.set(key, new_)
    return new_
  }

  /** `false`: not now. Up to half a minute nobody has to be told how long. */
  function fiveTakes(knob) {
    const { five } = door.knobs()?.takes ?? {}
    if (!five || five > TOO_LONG || !door.canTryFive(knob)) return false
    return five >= LONG ? aboutTime(say, five) : ''
  }

  const isHeld = knob => names(knob).some(name => now[name]?.held)
  const wordOf = (knob, value) => knob.words?.[value] ?? plain(value)
  const shapeOf = (knob, value = SIDES.map(side => now[side]?.value)) => knob.shapes.find(shape => SIDES.every((side, place) => shape[side] === value[place])) ?? knob.shapes.find(shape => Math.abs(Math.log(value[0] * shape.height / value[1] / shape.width)) < NEARLY)
  const saidOf = knob => knob.kind === 'size' ? SIDES.map(side => now[side]?.value).join(' × ') : knob.kind === 'switch' ? say(now[knob.id]?.value ? 'knobs.on' : 'knobs.off')
    : knob.kind === 'number' ? (value => value === undefined ? '' : worded(knob, value))(stands(knob).value) : wordOf(knob, now[knob.id]?.value)

  let reached = 0
  function shapesOf(knob) {
    const shape = shapeOf(knob), ring = one => { const svg = drawn(`<path d="${ringed(46, 46, 7 + knob.shapes.indexOf(one) * 17)}"/>`, 'knob-ring'); svg.setAttribute('viewBox', '0 0 46 46'); svg.setAttribute('preserveAspectRatio', 'none'); return svg }
    const turnTo = one => turn(Object.fromEntries(SIDES.map(side => [side, one[side]])))
    const seen = knob.shapes.slice(0, SHOWN), more = knob.shapes.slice(SHOWN)
    const icon = one => { const long = 27 / Math.max(one.width, one.height); const sheet = el('i'); sheet.style.cssText = `width:${Math.round(one.width * long)}px;height:${Math.round(one.height * long)}px`; return sheet }
    const all = el('div', 'knob-shapes', ...seen.map(one => {
      const choice = button('knob-shape', () => turnTo(one), one === shape && ring(one), icon(one))
      Object.assign(choice, { title: one.name, ariaLabel: one.name, ariaPressed: String(one === shape) })
      return choice
    }))
    if (more.length) {
      const opens = button('knob-shape', () => openList(opens, knob.name, ({ close }) => more.map(one => listRow({ name: one.name, value: `${one.width} × ${one.height}`, on: one === shape, act() { close(); turnTo(one) } }))), more.includes(shape) && ring(shape), more.includes(shape) ? icon(shape) : sign('more'))
      opens.ariaLabel = knob.name
      all.append(opens)
    }
    return [reached > Date.now() ? el('span', 'knob-reach', say('knobs.reach', { low: knob.width.low, high: knob.width.high })) : all]
  }
  const sideFields = knob => SIDES.map(side => field({
    knob: { ...knob[side], name: say(`cards.dial.${side}`), whole: true }, name: 'knob-number', beyond: reach,
    typed(value) { asked = { [side]: value }; turn({ [side]: value }) }
  }))
  let sides = []
  let asked = null
  function reach() { reached = Date.now() + SAYS; setTimeout(show, SAYS + 20) }

  function choiceOf(knob) {
    const value = now[knob.id]?.value, name = el('span', 'knob-quiet', knob.name), says = el('span', `knob-chosen ${isHeld(knob) ? 'knob-held' : ''}`, wordOf(knob, value))
    if (knob.kind === 'switch') {
      const flips = button('knob-choice', () => turn({ [knob.id]: !value }), name, says)
      flips.ariaPressed = String(Boolean(value))
      says.textContent = saidOf(knob)
      return flips
    }
    let all = false
    const opens = button('knob-choice', () => openList(opens, knob.name, ({ close, again }) => {
      const first = [...new Set([...knob.tried, value].filter(Boolean))], rest = knob.all.filter(other => !first.includes(other) && other !== knob.brought?.was[knob.id])
      const five = knob.id !== 'model' && knob.tried.length > 1 ? fiveTakes(knob) : false
      return [
        ...(all ? [...first, ...rest] : first).map(one => listRow({ face: door.face?.(knob, one), name: wordOf(knob, one), value: one === knob.tested && first.length > 1 ? say('knobs.tested.word') : undefined, on: one === value, act() { close(); if (one !== value) turn({ [knob.id]: one }) } })),
        !all && rest.length > 0 && listRow({ name: say('knobs.all', { count: rest.length }), kind: 'knob-apart', act() { all = true; again() } }),
        five !== false && listRow({ name: five ? say('knobs.try_five.long', { time: five }) : say('knobs.try_five'), kind: 'knob-apart', act() { close(); door.tryFive(knob.id) } })
      ].filter(Boolean)
    }), name, says, sign('more'))
    return opens
  }

  function seedOf(knob) {
    const one = field({ knob: { ...SEED, name: knob.name }, name: 'knob-number knob-seed', typed: seed => turn({ seed }) })
    one.write(now.seed?.value ?? 0)
    one.input.style.width = `${Math.max(4, one.input.value.length)}ch`
    return el('label', 'knob-choice', el('span', 'knob-quiet', knob.name), one.element)
  }

  const stylesRow = left => button('knob-choice', () => door.openStyles(), el('span', 'knob-quiet', 'LoRA'), el('span', 'knob-chosen', left ? say('knobs.left', { styles: left.join(', ') }) : say('desk.none')), sign('more'))

  /** Everything there is, with its value. A touch puts it on the sheet, another one takes it back. */
  function openOthers(anchor) {
    openList(anchor, say('knobs.others'), ({ close, again }) => {
      const out = outside().filter(knob => knob.id !== 'seed'), seed = knobs.find(knob => knob.id === 'seed'), five = seed ? fiveTakes(seed) : false
      const lay = names_ => { door.layOut(names_); setTimeout(again) }
      return [
        ...single().filter(knob => knob.id !== 'seed').map(knob => listRow({ name: knob.title ? `${knob.name} ${knob.title}` : knob.name, value: saidOf(knob), lies: out.includes(knob), act() {
          let next = out.includes(knob) ? out.filter(other => other !== knob) : [...out, knob]
          if (next.length > MOST) next.splice(next.findLastIndex(other => other !== knob && !isHeld(other)), 1)
          lay([...new Set(next.flatMap(names))])
        } })),
        ...(door.others?.() ?? []).map(({ name, act }) => listRow({ name, kind: 'knob-apart', act() { close(); act() } })),
        door.outside() && listRow({ name: say('cards.rulers.usual'), kind: 'knob-apart', act() { lay() } }),
        five !== false && listRow({ name: five ? `${say('knobs.five_seeds')}, ${five}` : say('knobs.five_seeds'), kind: 'knob-apart', act() { close(); door.tryFive('seed') } })
      ].filter(Boolean)
    })
  }

  function othersRow() {
    const opens = button('knob-choice', () => openOthers(opens), el('span', '', say('knobs.others')), sign('more'))
    const mine = knobs.filter(isHeld), undo = door.undo?.()
    const gives = mine.length ? button('knob-give', () => door.giveBack([...new Set(mine.flatMap(names))]), mine.length > 1 ? say('cards.give_back_all') : say('desk.give_back', { name: spaced(mine[0].name) })) : undo ? button('knob-give', undo, say('desk.take_back')) : ''
    return [opens, gives]
  }

  /** A word with a ring around it while it is the one. */
  function pick(on, name, act, seed) {
    const choice = button('knob-pick', act, el('span', '', name))
    choice.ariaPressed = String(on)
    if (on) requestAnimationFrame(() => choice.prepend(drawn(`<path d="${ringed(choice.offsetWidth, choice.offsetHeight, seed)}"/>`, 'knob-ring')))
    return choice
  }

  function whenRow() {
    const { quick, at_once, seconds } = door.knobs()?.takes ?? {}
    if (!quick) return seconds ? [el('span', 'knob-quiet', aboutTime(say, seconds))] : []
    return [[true, 'cards.at_once'], [false, 'cards.at_once.not']].map(([on, key]) => pick(Boolean(at_once) === on, say(key), () => door.drawAtOnce(on), on ? 29 : 46))
  }

  /** A row is made anew only when what it shows has changed, and never while somebody writes in it. */
  const shown = new WeakMap()
  function fill(row, key, make) {
    const wanted = JSON.stringify(key)
    if (shown.get(row) === wanted) return
    const active = document.activeElement, inside = row.contains(active)
    if (inside && active.tagName === 'INPUT') return void active.addEventListener('blur', () => setTimeout(show), { once: true })
    shown.set(row, wanted)
    const place = inside ? [...row.querySelectorAll('button, input')].indexOf(active) : -1
    row.replaceChildren(...make())
    if (inside) row.querySelectorAll('button, input')[place]?.focus({ preventScroll: true, focusVisible: false })
  }

  function show() {
    now = door.values()
    const told = door.knobs()
    if (told) knobs = told.knobs
    now = drawnWith(now, knobs)
    const key = door.key?.()
    if (key && key.parentElement !== foot) foot.append(key)
    if (!knobs.length) return
    const lang = document.documentElement.lang, out = outside(), numbers = out.filter(knob => knob.kind === 'number')
    const wanted = numbers.map(knob => ({ knob, its: rulerOf(knob) })), order = JSON.stringify(numbers.map(knob => [keyOf(knob), made.get(keyOf(knob)).told]))
    if (order !== known) known = order, rulers.replaceChildren(...wanted.map(({ its }) => its.element))
    rulers.hidden = !numbers.length
    lamps.show()
    // an AI gives one reason for all it turned, and it stands once
    const reasons = new Set()
    for (const { knob, its } of wanted) {
      const stand = stands(knob), why = `${stand.by} ${stand.why}`
      its.set({ ...stand, ...reasons.has(why) && { by: '', why: '' }, five: fiveTakes(knob), brought: broughtTo(knob, now) })
      if (stand.why) reasons.add(why)
    }
    for (const key of made.keys()) if (!numbers.some(knob => keyOf(knob) === key)) made.delete(key)

    const size = out.find(knob => knob.kind === 'size'), choices = out.filter(knob => ['choice', 'switch'].includes(knob.kind)), seed = now.seed?.value !== undefined && out.find(knob => knob.kind === 'seed')
    if (asked && !reached && Object.entries(asked).some(([side, value]) => !same(value, now[side]?.value))) asked = null, reach()
    if (reached && reached <= Date.now()) reached = 0, asked = null
    fill(shapes, size && [lang, size, SIDES.map(side => now[side]?.value), reached > 0], () => size ? shapesOf(size) : [])
    fill(sideRow, size && [lang, size.width, size.height], () => { sides = size ? sideFields(size) : []; return sides.length ? [sides[0].element, '×', sides[1].element] : [] })
    if (size) sides.forEach((one, place) => { one.write(now[SIDES[place]]?.value ?? 0); one.element.classList.toggle('knob-held', isHeld(size)) })
    sizeSays.textContent = size ? broughtTo(size, now) : ''
    sizes.hidden = !size
    const left = told?.left, bare = Boolean(door.openStyles) && (door.wearsStyles?.() ?? true) && !door.outside() && !knobs.some(knob => knob.style)
    fill(lists, [lang, choices, choices.map(knob => [now[knob.id]?.value, isHeld(knob)]), bare, left, seed && now.seed.value, fiveTakes(SEED)], () => [...choices.map(choiceOf), bare && stylesRow(left), seed && seedOf(seed)].filter(Boolean))
    lists.hidden = !lists.childElementCount
    listsSay.textContent = choices.map(knob => lacks(knob, now)).filter(Boolean).join(' ')
    const mine = knobs.filter(isHeld).map(keyOf)
    fill(others, [lang, mine, Boolean(door.undo?.())], othersRow)
    fill(when, [lang, door.knobs()?.takes], whenRow)
    foot.hidden = !key && !when.childElementCount
    if (lamps.busy() || wanted.some(({ its }) => its.busy())) return
    // a row that comes or goes would move the ruler away from under the hand
    for (const [place, more] of [[first, door.first?.() ?? []], [extra, door.extra?.() ?? []]]) {
      place.hidden = !more.length
      if (more.length !== place.childElementCount || more.some((one, n) => place.children[n] !== one)) place.replaceChildren(...more)
    }
  }
  door.heed(show)
  return element
}
