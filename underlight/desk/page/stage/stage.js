import { add, around, back, clamp, column, degrees, dot, join, less, long, round, times, turn, unit } from './math.js'
import { drawer, Flat } from './draw.js'
import { reach, turnOf } from './figure.js'
import { panel } from './panel.js'
import { Seeing } from './seeing.js'
import { HAND, Setting, inside, joint, looksFrom, outside } from './setting.js'
import { shelf } from './shelf.js'

const css = name => new URL(name, import.meta.url).href
const HANDLES = ['head', 'chest', 'hips', ...['left', 'right'].flatMap(side => ['elbow', 'hand', 'knee', 'foot'].map(limb => `${side}_${limb}`))]
const SLOW = 1200

/**
 * A stage to set up by hand. Returns an element to put where the picture was.
 *
 * `given` is what `open_stage` answered. `keep(stage)` writes down what was moved, `draw({ stage, words, strength })` draws from it, `away()`
 * puts it away. `strength` is `{ value, given, held }`, how strictly the picture keeps to the stage, or nothing.
 * `models` is `{ all: [{ id, name }], now, held }`. `more` are further buttons, `{ say, act, told }`; `told` is shown while it goes on.
 * `takePose(file)` answers the pose in a picture, or nothing.
 */
export function stage({ given, words = '', strength = null, models = null, say, keep, draw, away, more = [], takePose = null }) {
  const host = document.createElement('div'), root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <link rel="stylesheet" href="${css('../lamp/lamp.css')}"><link rel="stylesheet" href="${css('stage.css')}">
    <form class="room">
      <header><h2></h2><div class="shelf" role="group"></div><button type="button" id="all-back" hidden></button><button type="button" id="undo"></button><button type="button" id="put-away"></button></header>
      <div class="view"><div class="set" tabindex="0" role="application"><canvas></canvas>
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none"><path class="ring"/></svg><button type="button" class="turner" tabindex="-1" hidden></button>
        ${HANDLES.map(name => `<button type="button" class="joint" data-joint="${name}" tabindex="-1" hidden></button>`).join('')}
        <p class="hint" role="status"></p></div></div>
      <div class="panel"></div>
      <div class="say"><input id="words" autocomplete="off" maxlength="600"><button id="draw"></button></div>
    </form>`
  const $ = id => root.querySelector(id)
  let canvas = $('canvas')
  const set = $('.set'), hint = $('.hint'), knob = $('.turner'), dots = [...root.querySelectorAll('.joint')], written = $('#words')
  $('h2').textContent = say('stage.title')
  for (const [id, key] of [['#all-back', 'all_back'], ['#undo', 'undo'], ['#put-away', 'away'], ['#draw', 'draw']]) $(id).textContent = say(`stage.${key}`)
  $('.shelf').setAttribute('aria-label', say('stage.shelf'))
  set.setAttribute('aria-label', say('stage.set'))
  knob.setAttribute('aria-label', say('stage.turn'))
  written.placeholder = say('stage.words')
  written.setAttribute('aria-label', say('stage.words'))
  written.value = words
  dots.forEach(dot => dot.setAttribute('aria-label', say(`stage.joint.${dot.dataset.joint.split('_').at(-1)}`)))

  const setting = new Setting(given, () => later()), starts = given.starts ?? {}
  let now = structuredClone(given.stage), picked = '', standing = [], seeing = null, drawn = null, due = 0, gone = false, moved = false, saving = 0, busy = null, shaped = ''
  const past = []

  const named = name => now.things.find(thing => thing.name === name)
  const one = name => standing.find(there => there.thing.name === name)

  /** Everything a hand does ends here. `held` names what the person takes for themselves. */
  function change(next, ...held) {
    now = { ...now, ...next, held: [...new Set([...(now.held ?? []), ...held])] }
    if (!moved) { moved = true; hint.hidden = true }
    later()
    clearTimeout(saving)
    saving = setTimeout(save, SLOW)
  }
  const changeThing = (name, values) => change({ things: now.things.map(thing => thing.name === name ? { ...thing, ...values } : thing) }, name)
  const changeJoints = (name, turns) => changeThing(name, { joints: { ...named(name).joints, ...turns } })
  const changeCamera = values => change({ camera: { ...now.camera, ...values } }, ...Object.keys(values).map(name => `camera.${name}`))
  const changeLamp = values => change({ lamp: { ...now.lamp, ...values } }, ...Object.keys(values).map(name => `lamp.${name}`))
  const save = () => { clearTimeout(saving); saving = 0; return keep(now) }
  const remember = () => { past.push(structuredClone(now)); if (past.length > 60) past.shift(); $('#undo').disabled = false }

  const tell = key => { hint.hidden = !key; hint.textContent = key ? say(key) : '' }

  function undo() {
    const before = past.pop()
    if (!before) return
    now = before
    if (!named(picked)) picked = ''
    $('#undo').disabled = !past.length
    later()
    clearTimeout(saving)
    saving = setTimeout(save, SLOW)
  }

  /** Let go: everything of the person's, or one name, goes back to what it was before they took it. */
  function giveBack(names = now.held ?? []) {
    remember()
    let next = { ...now, held: (now.held ?? []).filter(name => !names.includes(name)) }
    for (const name of names) {
      if (!(name in starts)) continue
      const [part, word] = name.split('.')
      if (name === 'size') next.size = starts[name]
      else if (word && (part === 'camera' || part === 'lamp')) next = { ...next, [part]: { ...next[part], [word]: starts[name] } }
      else if (starts[name]) next.things = next.things.map(thing => thing.name === name ? starts[name] : thing)
    }
    now = next
    later()
    save()
  }

  function pick(name) { if (picked !== name) { picked = name; later() } }

  function add_(shape, at, more = {}) {
    remember()
    const count = names => { let n = 1; while (now.things.some(thing => thing.name.toLowerCase() === `${names} ${n}`.toLowerCase())) n++; return `${names} ${n}` }
    const facing = Math.round(looksFrom(now.camera))
    const thing = { name: count(say(`stage.shape.${shape}`)), shape, at, turn: around(shape === 'figure' ? facing + 15 : shape === 'wall' ? facing : 0), ...(shape === 'figure' ? { build: 'woman', height: 1.65, pose: 'at_ease' } : { size: given.shapes[shape] }), ...more }
    change({ things: [...now.things, thing] }, thing.name)
    pick(thing.name)
    return thing.name
  }

  /** A free place near the middle of the picture. */
  function room(wide = 0.5) {
    const { looks_at: to, at } = now.camera, side = unit([at[1] - to[2], 0, to[0] - at[0]])
    for (const off of [0, 1, -1, 2, -2, 3, -3, 4]) {
      const place = [to[0] + side[0] * off * 0.75, to[2] + side[2] * off * 0.75]
      if (now.things.every(thing => thing.shape === 'wall' || Math.hypot(thing.at[0] - place[0], thing.at[1] - place[1]) > wide + (thing.size?.[0] ?? 0.4) / 2)) return place.map(value => round(value))
    }
    return [round(to[0]), round(to[2])]
  }

  function takeAway(name = picked) {
    if (!name) return
    remember()
    change({ things: now.things.filter(thing => thing.name !== name).map(thing => thing.on === name ? { ...thing, on: '' } : thing), held: (now.held ?? []).filter(held => held !== name) })
    pick('')
  }

  const later = () => { due ||= requestAnimationFrame(() => { due = 0; paint() }) }

  function paint() {
    if (gone) return
    standing = setting.placed(now)
    seeing = new Seeing(now)
    if (shaped !== `${now.size}`) { shaped = `${now.size}`; arrange() }
    set.style.setProperty('--shape', now.size[0] / now.size[1])
    const { width, height } = set.getBoundingClientRect()
    if (!width) return
    const scale = Math.min(devicePixelRatio, 1.5), wide = Math.round(width * scale), high = Math.round(height * scale)
    if (canvas.width !== wide || canvas.height !== high) Object.assign(canvas, { width: wide, height: high })
    drawn.draw(now, standing, picked)
    place()
    $('#all-back').hidden = !now.held?.length
    lower.show({ stage: now, picked: named(picked), standing, starts })
  }

  /** The dots on the joints and the ring on the floor. */
  function place() {
    const here = one(picked), person = here?.figure
    const at = spot => { const [x, y, far] = seeing.spot(spot); return far > 0.1 ? [x * 100, y * 100] : null }
    const put = (element, spot) => {
      element.hidden = !spot || spot[0] < -2 || spot[0] > 102 || spot[1] < -2 || spot[1] > 102
      if (!element.hidden) Object.assign(element.style, { left: `${spot[0]}%`, top: `${spot[1]}%` })
    }
    const shown = person && busy?.kind !== 'move' && largeEnough(here)
    dots.forEach(dot => put(dot, shown && !(dot.dataset.joint === 'hips' && setting.sits(here.thing)) ? at(handle(here, dot.dataset.joint)) : null))
    const ring = $('.ring')
    if (!here) { ring.setAttribute('d', ''); knob.hidden = true; return }
    const wide = person ? 0.36 : Math.max(here.thing.size[0], here.thing.size[2]) / 2 + 0.16, low = person ? groundOf(here) : here.foot[1]
    const points = Array.from({ length: 49 }, (_, n) => at([here.foot[0] + Math.sin(n / 24 * Math.PI) * wide, low + 0.005, here.foot[2] + Math.cos(n / 24 * Math.PI) * wide]))
    ring.setAttribute('d', points.map((point, n) => point ? `${n && points[n - 1] ? 'L' : 'M'}${point[0]} ${point[1]}` : '').join(''))
    put(knob, at([here.foot[0] + here.frame[2] * wide, low + 0.005, here.foot[2] + here.frame[8] * wide]))
  }

  /** From far away the joints lie on top of each other, and one could only take the wrong one. */
  const largeEnough = here => seeing.zoom * here.thing.height / Math.max(seeing.spot(joint(here, 'chest'))[2], 0.1) * set.clientHeight / now.size[1] > 150

  const groundOf = here => { let low = Infinity; for (let n = 1; n < here.figure.points.length; n += 3) low = Math.min(low, here.figure.points[n]); return low + here.foot[1] }
  const handle = (here, name) => name === 'head' ? outside(here, add(here.figure.places.head, turn(here.figure.frames.head, [0, 0.045 * here.thing.height, 0]))) : joint(here, name === 'chest' ? 'neck' : name)

  // hands on the stage

  const where = event => { const box = set.getBoundingClientRect(); return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height] }
  const touches = new Map()

  set.addEventListener('pointerdown', event => {
    if (event.button > 2 || busy && event.pointerType !== 'touch') return
    event.preventDefault()
    set.classList.add('by-hand')
    set.focus({ preventScroll: true })
    touches.set(event.pointerId, [event.clientX, event.clientY])
    set.setPointerCapture(event.pointerId)
    if (touches.size === 2) return begin({ kind: 'pinch', apart: apart(), camera: now.camera, middle: middle() })
    if (busy) return
    const at = where(event), target = event.target
    if (target === knob) return begin({ kind: 'turn', id: event.pointerId })
    if (target.classList.contains('joint')) return begin({ kind: 'joint', id: event.pointerId, name: target.dataset.joint, from: named(picked), here: one(picked), start: at })
    const hit = event.button === 0 && !event.shiftKey ? seeing.hit(at, standing, setting) : null
    const free = hit && (hit.one.thing.shape !== 'wall' || hit.one.thing.name === picked)
    begin(free ? { kind: 'move', id: event.pointerId, name: hit.one.thing.name, start: at, foot: seeing.spot(footOf(hit.one)), still: true }
      : { kind: event.button === 2 || event.shiftKey ? 'shift' : 'around', id: event.pointerId, start: at, camera: now.camera, still: true, tapped: hit?.one.thing.name ?? '' })
  })

  const footOf = there => [there.foot[0], there.figure ? groundOrSeat(there) : there.foot[1], there.foot[2]]
  const groundOrSeat = there => there.thing.on ? topUnder(there) : groundOf(there)
  const topUnder = there => { const under = one(there.thing.on); return under ? under.foot[1] + under.thing.size[1] : 0 }
  const apart = () => { const [a, b] = [...touches.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]) }
  const middle = () => { const [a, b] = [...touches.values()], box = set.getBoundingClientRect(); return [(a[0] + b[0]) / 2 / box.width, (a[1] + b[1]) / 2 / box.height] }

  function begin(what) {
    if (!what.still) remember()
    busy = what
    set.classList.add('busy')
  }

  set.addEventListener('pointermove', event => {
    if (touches.has(event.pointerId)) touches.set(event.pointerId, [event.clientX, event.clientY])
    if (!busy) return hover(event)
    if (busy.kind === 'pinch') return touches.size === 2 && pinch()
    if (busy.id !== event.pointerId) return
    const at = where(event)
    if (busy.still) {
      const box = set.getBoundingClientRect()
      if (Math.hypot((at[0] - busy.start[0]) * box.width, (at[1] - busy.start[1]) * box.height) < 4) return
      busy.still = false
      remember()
      if (busy.kind === 'move') pick(busy.name)
    }
    ;({ move, turn: turnTo, joint: pull, around: goAround, shift })[busy.kind](at, event)
  })

  const end = event => {
    touches.delete(event.pointerId)
    if (!busy || busy.id !== undefined && busy.id !== event.pointerId) return
    const was = busy
    busy = null
    set.classList.remove('busy')
    if (was.still) pick(was.name ?? was.tapped)
    later()
  }
  set.addEventListener('pointerup', end)
  set.addEventListener('pointercancel', end)
  set.addEventListener('contextmenu', event => event.preventDefault())
  set.addEventListener('wheel', event => { event.preventDefault(); nearer(Math.exp(clamp(event.deltaY, -120, 120) * 0.0016)) }, { passive: false })

  let hovered = 0
  function hover(event) {
    if (event.pointerType !== 'mouse' || hovered) return
    const onButton = event.target.tagName === 'BUTTON', at = where(event)
    hovered = requestAnimationFrame(() => {
      hovered = 0
      if (gone || busy || !seeing) return
      const hit = onButton ? null : seeing.hit(at, standing, setting)
      set.classList.toggle('over', Boolean(hit && (hit.one.thing.shape !== 'wall' || hit.one.thing.name === picked)))
    })
  }

  /** What is pushed stays under the hand: on the floor, or on the top of whatever the hand is over. */
  function move(at) {
    const spot = [busy.foot[0] + at[0] - busy.start[0], busy.foot[1] + at[1] - busy.start[1]], thing = named(busy.name)
    let best = null
    for (const under of standing) {
      if (under.figure || under.thing.shape === 'wall' || under.thing.name === thing.name || restsOn(under.thing, thing.name)) continue
      const high = under.foot[1] + under.thing.size[1], place = seeing.onLevel(spot, high)
      if (!place) continue
      const local = inside(under, place)
      if (Math.abs(local[0]) > under.thing.size[0] / 2 || Math.abs(local[2]) > under.thing.size[2] / 2) continue
      if (!best || high > best.high) best = { high, place, under }
    }
    const place = best?.place ?? seeing.onLevel(spot, 0)
    if (!place || Math.hypot(place[0] - now.camera.at[0], place[2] - now.camera.at[1]) > 30) return
    const at2 = [round(place[0]), round(place[2])]
    changeThing(thing.name, { on: best?.under.thing.name ?? '', at: best ? setting.spotOn(thing, best.under, at2) : at2 })
  }

  const restsOn = (thing, name, seen = 0) => Boolean(thing.on) && seen < 9 && (thing.on === name || restsOn(named(thing.on) ?? {}, name, seen + 1))

  function turnTo(at) {
    const here = one(picked), place = seeing.onLevel(at, here.figure ? groundOf(here) : here.foot[1])
    if (!place) return
    const to = degrees(Math.atan2(place[0] - here.foot[0], place[2] - here.foot[2])), five = Math.round(to / 5) * 5
    changeThing(picked, { turn: around(Math.abs(to - five) < 1.5 ? five : Math.round(to)) })
  }

  function pull(at) {
    const { name, here, from } = busy, [side, limb] = name.includes('_') ? name.split('_') : ['', name]
    const to = inside(here, seeing.facing(at, handle(here, name))), { figure } = here
    const keepJoints = turns => changeJoints(from.name, Object.fromEntries(Object.entries({ ...from.joints, ...turns })))
    if (limb === 'hand' || limb === 'foot') return keepJoints(setting.hold(here, name, outside(here, to)))
    if (limb === 'elbow' || limb === 'knee') {
      const end = limb === 'elbow' ? 'hand' : 'foot'
      return keepJoints(reach(figure, `${side}_${end}`, figure.places[`${side}_${end}`], less(to, figure.places[`${side}_${limb === 'elbow' ? 'arm' : 'leg'}`])))
    }
    if (limb === 'head') {
      const [across, down] = [at[0] - busy.start[0], at[1] - busy.start[1]], seen = dot(turn(here.frame, column(figure.frames.head, 2)), seeing.eyes.ahead) > 0 ? -1 : 1
      const was = [setting.turnsOf(from).neck ?? [0, 0, 0], setting.turnsOf(from).head ?? [0, 0, 0]]
      const [a, b] = [clamp(down * 160, -60, 60), clamp(across * 260 * seen, -110, 110)]
      return keepJoints(Object.fromEntries(['neck', 'head'].map((bone, n) => [bone, [round(clamp(was[n][0] + a / 2, -45, 45), 1), was[n][1] ?? 0, round(clamp((was[n][2] ?? 0) + b / 2, -55, 55), 1)]])))
    }
    if (limb === 'chest') {
      const root = figure.places.waist, by = shortest(unit(less(figure.places.neck, root)), unit(less(to, root)), 55)
      return keepJoints({ waist: turnOf(join(back(figure.frames.hips), by, figure.frames.waist), 'waist', '') })
    }
    const off = less(to, figure.places.hips), turns = {}
    for (const foot of ['left_foot', 'right_foot']) {
      Object.assign(turns, reach(figure, foot, less(figure.places[foot], off)))
      const moved = setting.figure({ ...from, joints: { ...from.joints, ...turns } })
      const flat = join(back(moved.frames[foot.replace('foot', 'knee')]), figure.frames[foot])
      turns[foot] = [round(degrees(Math.atan2(-flat[5], flat[4])), 1), setting.turnsOf(from)[foot]?.[1] ?? 0]
    }
    keepJoints(turns)
  }

  /** The turn that brings one direction onto another, no further than `most` degrees. */
  function shortest(one, two, most) {
    const axis = [one[1] * two[2] - one[2] * two[1], one[2] * two[0] - one[0] * two[2], one[0] * two[1] - one[1] * two[0]], sine = long(axis)
    if (sine < 1e-5) return [1, 0, 0, 0, 1, 0, 0, 0, 1]
    const angle = Math.min(Math.atan2(sine, dot(one, two)), most * Math.PI / 180), [x, y, z] = times(axis, 1 / sine), c = Math.cos(angle), s = Math.sin(angle), t = 1 - c
    return [t * x * x + c, t * x * y - s * z, t * x * z + s * y, t * x * y + s * z, t * y * y + c, t * y * z - s * x, t * x * z - s * y, t * y * z + s * x, t * z * z + c]
  }

  // the camera

  function goAround(at) {
    const { camera } = busy, off = [camera.at[0] - camera.looks_at[0], camera.height - camera.looks_at[1], camera.at[1] - camera.looks_at[2]], flat = Math.hypot(off[0], off[2])
    const turned = Math.atan2(off[0], off[2]) - (at[0] - busy.start[0]) * 3.4, far = long(off)
    const pitch = clamp(Math.atan2(off[1], flat) + (at[1] - busy.start[1]) * 2.2, -1.2, 1.45)
    let high = camera.looks_at[1] + Math.sin(pitch) * far, wide = Math.cos(pitch) * far
    if (high < 0.05) { high = 0.05; wide = Math.sqrt(Math.max(far ** 2 - (high - camera.looks_at[1]) ** 2, 0.04)) }
    changeCamera({ at: [round(camera.looks_at[0] + Math.sin(turned) * wide), round(camera.looks_at[2] + Math.cos(turned) * wide)], height: round(high) })
  }

  /** Over somebody's shoulder, towards whom they face, as `behind` in `stage/aiming.py`. */
  function lookPast(name) {
    remember()
    const who = one(name), chest = joint(who, 'chest'), ahead = [who.frame[2], 0, who.frame[8]]
    const others = standing.filter(there => there !== who && there.figure).map(there => less(joint(there, 'chest'), chest)).filter(off => dot(off, ahead) > 0.2).sort((a, b) => long(a) - long(b))
    const off = others[0] ?? times(ahead, 3), way = unit([off[0], 0, off[2]]), far = 0.95, aside = times([-way[2], 0, way[0]], 0.16 + 0.42 * far)
    const eye = add(add(chest, times(way, -far)), aside), to = add(add(chest, off), times(aside, -0.25))
    changeCamera({ at: [round(eye[0]), round(eye[2])], height: round(joint(who, 'neck')[1] + 0.12), looks_at: to.map(value => round(value)) })
    pick('')
  }

  function shift(at) { slide(busy.camera, at[0] - busy.start[0], at[1] - busy.start[1]) }

  function slide(camera, across, down) {
    const { right, up } = seeing.eyes, far = long(less(camera.looks_at, [camera.at[0], camera.height, camera.at[1]])), by = far / seeing.zoom
    let off = add(times(right, -across * now.size[0] * by), times(up, down * now.size[1] * by))
    if (camera.height + off[1] < 0.05) off = [off[0], 0.05 - camera.height, off[2]]
    changeCamera({ at: [round(camera.at[0] + off[0]), round(camera.at[1] + off[2])], height: round(camera.height + off[1]), looks_at: add(camera.looks_at, off).map(value => round(value)) })
  }

  function nearer(by, camera = now.camera) {
    if (!busy && !saving) remember()
    const to = camera.looks_at, off = less([camera.at[0], camera.height, camera.at[1]], to), far = long(off), share = clamp(far * by, 0.35, 35) / far
    changeCamera({ at: [round(to[0] + off[0] * share), round(to[2] + off[2] * share)], height: round(Math.max(0.05, to[1] + off[1] * share)) })
  }

  function pinch() {
    nearer(busy.apart / Math.max(apart(), 1), busy.camera)
    const [x, y] = middle()
    slide(now.camera, x - busy.middle[0], y - busy.middle[1])
    Object.assign(busy, { camera: now.camera, apart: apart(), middle: [x, y] })
  }

  set.addEventListener('keydown', event => {
    if (event.target !== set) return
    set.classList.remove('by-hand')
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[event.key], thing = named(picked)
    if (event.key === 'Tab' || !way && !['Delete', 'Backspace', ',', '.', '+', '-', 'Enter', ' '].includes(event.key)) return
    event.preventDefault()
    event.stopPropagation()
    if (event.key === 'Enter' || event.key === ' ') { const names = ['', ...now.things.map(one => one.name)]; return pick(names[(names.indexOf(picked) + 1) % names.length]) }
    if (event.key === '+' || event.key === '-') return nearer(event.key === '+' ? 0.94 : 1.06)
    if (event.key === 'Delete' || event.key === 'Backspace') return takeAway()
    remember()
    if (!thing) return way && slide(now.camera, -way[0] * 0.03, way[1] * 0.03)
    if (!way) return changeThing(picked, { turn: around(thing.turn + (event.key === ',' ? -5 : 5)) })
    const { right, ahead } = seeing.eyes, flat = unit([ahead[0], 0, ahead[2]])
    changeThing(picked, { at: [0, 2].map((axis, n) => round(thing.at[n] + (right[axis] * way[0] + flat[axis] * way[1]) * 0.05)) })
  })
  root.addEventListener('keydown', event => {
    if (event.key === 'Escape') { event.stopPropagation(); picked ? pick('') : leave() }
    if (event.key.toLowerCase() === 'z' && (event.ctrlKey || event.metaKey) && event.composedPath()[0].tagName !== 'INPUT') { event.preventDefault(); undo() }
  })

  const leave = async () => { if (saving) await save(); away() }
  $('#undo').onclick = undo
  $('#all-back').onclick = () => giveBack()
  $('#undo').disabled = true
  $('#put-away').onclick = leave
  written.oninput = () => { $('#draw').disabled = !written.value.trim() }
  $('#draw').disabled = !words.trim()
  $('form').onsubmit = async event => {
    event.preventDefault()
    if (!written.value.trim()) return written.focus()
    clearTimeout(saving)
    saving = 0
    $('#draw').disabled = true
    await draw({ stage: now, words: written.value.trim(), ...lower.chosen() })
    if (!gone) $('#draw').disabled = false
  }

  const lower = panel({
    element: $('.panel'), given, setting, say, strength, models, more: more.map(({ say: words, act, told }) => ({ say: words, act: async () => { hint.textContent = told; hint.hidden = !told; await save(); if (!await act(now)) hint.hidden = true } })),
    remember, changeThing, changeCamera, changeLamp, change, takeAway, giveBack, pick, lookPast,
    mirror: name => { remember(); changeThing(name, { joints: mirrored(setting.turnsOf(named(name))) }) },
    fromPicture: takePose && (async (name, file) => {
      tell('stage.taking')
      const found = await takePose(file)
      tell('')
      if (!found || !named(name)) return
      remember()
      changeThing(name, { pose: found.pose, joints: found.joints, turn: around(Math.round(looksFrom(now.camera) + found.turn)) })
    }),
    small: (thing, canvas, camera) => picture(thing, canvas, camera)
  })

  /** One thing alone, small, on a slip of paper: for the shelf and the poses. */
  function picture(thing, target, { from = 25, height = 1.25 } = {}) {
    const [wide, high] = [target.width, target.height], broad = thing.shape === 'figure' ? thing.height * 0.62 : Math.hypot(thing.size[0], thing.size[2])
    const [there] = setting.placed({ things: [{ ...thing, at: [0, 0], on: '', up: 0 }] })
    let low = Infinity, top = -Infinity
    const { points } = there.figure ?? setting.shape(thing)
    for (let n = 1; n < points.length; n += 3) { low = Math.min(low, points[n]); top = Math.max(top, points[n]) }
    const middle = (low + top) / 2 + there.foot[1], far = Math.max((top - low) * 1.04, broad * high / wide) * 85 / 36 * Math.max(wide, high) / high
    const a = from * Math.PI / 180, small = { size: [wide, high], camera: { at: [Math.sin(a) * far, Math.cos(a) * far], height: middle + far * 0.16 * height, lens: 85, looks_at: [0, middle, 0] }, lamp: { comes_from: -50, height: 50, strength: 0.7 } }
    if (canvas.width < wide || canvas.height < high) Object.assign(canvas, { width: Math.max(canvas.width, wide), height: Math.max(canvas.height, high) })
    drawn.draw(small, [there], '', { bare: true, box: [0, 0, wide, high] })
    target.getContext('2d').drawImage(canvas, 0, canvas.height - high, wide, high, 0, 0, wide, high)
    later()
  }

  try {
    drawn = drawer(canvas, setting)
  } catch (error) {
    // a canvas that was asked for WebGL once gives no other pen
    console.info('the stage is drawn without shadows:', error.message)
    const plain = document.createElement('canvas')
    canvas.replaceWith(plain)
    canvas = plain
    drawn = new Flat(canvas, setting)
  }
  shelf({ element: $('.shelf'), set, given, say, picture, put: (shape, event) => put(shape, event), room })

  /** From the shelf: a touch puts it into the middle, a pull takes it along onto the stage. */
  function put(shape, event) {
    if (shape === 'two') {
      remember()
      // the one who waits on a new stage makes room
      if (now.things.length === 1 && !(now.held ?? []).length) { now = { ...now, things: [] }; standing = [] }
      const pair = given.pairs.talking, [x, z] = room(0.9), facing = looksFrom(now.camera)
      const at = turned => ({ at: [round(x + turned[0]), round(z + turned[2])] }), frame = [Math.cos(facing * Math.PI / 180), 0, Math.sin(facing * Math.PI / 180), 0, 1, 0, -Math.sin(facing * Math.PI / 180), 0, Math.cos(facing * Math.PI / 180)]
      pair.forEach((person, n) => add_('figure', [0, 0], { ...at(turn(frame, [person.at[0], 0, person.at[1]])), pose: person.pose, turn: around(Math.round(person.turn + facing)), build: n ? 'man' : 'woman', height: n ? 1.78 : 1.65 }))
      return
    }
    if (!event) return add_(shape, shape === 'wall' ? behind() : room((given.shapes[shape]?.[0] ?? 0.4) / 2 + 0.2))
    const at = where(event)
    if (at[0] < 0 || at[0] > 1 || at[1] < 0 || at[1] > 1) return
    const place = seeing.onLevel(at, 0) ?? [now.camera.looks_at[0], 0, now.camera.looks_at[2]]
    const name = add_(shape, [round(place[0]), round(place[2])])
    standing = setting.placed(now)
    touches.set(event.pointerId, [event.clientX, event.clientY])
    set.setPointerCapture(event.pointerId)
    begin({ kind: 'move', id: event.pointerId, name, start: at, foot: seeing.spot(footOf(one(name))), still: false })
    past.pop()
  }

  const behind = () => { const { at, looks_at: to } = now.camera, away = unit([to[0] - at[0], 0, to[2] - at[1]]); return [round(to[0] + away[0] * 1.8), round(to[2] + away[2] * 1.8)] }

  /** The hands' part lies under the picture or beside it, whichever leaves the picture larger. */
  function arrange() {
    const box = $('.room').getBoundingClientRect(), shape = now.size[0] / now.size[1]
    const fits = (wide, high) => high < 120 ? 0 : Math.min(wide, high * shape)
    const beside = box.width > 620 && box.height > 600 && fits(box.width - 340, box.height - 112) > fits(box.width, box.height - 300)
    $('.room').classList.toggle('beside', beside)
  }
  const looks = new ResizeObserver(() => { arrange(); later() })
  looks.observe(set)
  looks.observe($('.room'))
  hint.textContent = say('stage.hint')
  hint.hidden = Boolean(now.held?.length)
  host.leave = () => { if (!gone) { gone = true; if (saving) save(); drawn?.away() } }
  /** What somebody else set meanwhile, such as the person's AI. */
  host.take = answer => { if (busy) return; past.push(now); $('#undo').disabled = false; now = structuredClone(answer.stage); Object.assign(starts, answer.starts); if (!named(picked)) picked = ''; later() }
  new MutationObserver((_, watch) => { if (!host.isConnected) { watch.disconnect(); host.leave() } }).observe(document.documentElement, { childList: true, subtree: true })
  later()
  return host
}

const mirrored = turns => Object.fromEntries(Object.entries(turns).map(([name, value]) => name.startsWith('left_') ? [name.replace('left', 'right'), value] : name.startsWith('right_') ? [name.replace('right', 'left'), value] : [name, [value[0], -(value[1] ?? 0) || 0, -(value[2] ?? 0) || 0]]))

export { HAND }
