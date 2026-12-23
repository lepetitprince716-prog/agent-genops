import { add, around, back, clamp, column, degrees, dot, join, less, long, round, times, turn, unit } from './math.js'
import { drawer, Flat } from './draw.js'
import { reach, turnOf } from './figure.js'
import { alike, joined } from './joined.js'
import { panel } from './panel.js'
import { Seeing } from './seeing.js'
import { HAND, Setting, aroundCamera, inside, joint, looksFrom, outside } from './setting.js'
import { shelf } from './shelf.js'

const css = name => new URL(name, import.meta.url).href
const HANDLES = ['head', 'chest', 'hips', ...['left', 'right'].flatMap(side => ['elbow', 'hand', 'knee', 'foot'].map(limb => `${side}_${limb}`))]
const SLOW = 1200
const WINDOW = [1.2, 1.2, 0.9]

/**
 * A stage to set up by hand. Returns an element to put where the picture was.
 *
 * `given` is what `open_stage` answered; `given.picked` names who is in the hand from the beginning. `keep(stage)` writes down what was moved and answers with the stage that is written now, `draw({ stage, words, prompt, strength, model })` draws
 * from it, `away()` puts it away. `strength` is `{ value, held }`, how strictly the picture keeps to the stage, or nothing; the tested one lies with each of the models.
 * `models` is `{ all: [{ id, name }], now, held }`, `press(model)` what the one button says for it, `prompt` the words an AI wrote for the model.
 * `more` are further buttons, `{ say, act, told }`; `told` is shown while it goes on. `takePose(file)` answers the pose in a picture, or nothing.
 * `begun` is `{ title, words, beside }` for a card that is about one person: they are in the hand from the beginning, and `beside` is a picture whose pose they may take.
 * `heard()` is called when the sentence changes, or the words for the model under it.
 */
export function stage({ given, words = '', prompt = '', strength = null, models = null, say, keep, draw, away, press, heard = () => {}, more = [], takePose = null, begun = null }) {
  const host = document.createElement('div'), root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <link rel="stylesheet" href="${css('../knobs/knobs.css')}"><link rel="stylesheet" href="${css('../lamp/lamp.css')}"><link rel="stylesheet" href="${css('stage.css')}">
    <form class="room">
      <header><h2></h2><div class="shelf" role="group"></div><button type="button" id="all-back" hidden></button><button type="button" id="undo"></button><button type="button" id="put-away"></button></header>
      <div class="view"><div class="set" tabindex="0" role="application"><canvas></canvas>
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none"><path class="ring"/></svg><button type="button" class="turner" tabindex="-1" hidden></button>
        ${HANDLES.map(name => `<button type="button" class="joint" data-joint="${name}" tabindex="-1" hidden></button>`).join('')}
        <div class="strengths" aria-hidden="true" hidden></div><p class="hint" role="status"></p></div></div>
      <div class="panel"></div>
      <div class="how"></div>
      <textarea id="prompt" lang="en" rows="2" spellcheck="false" hidden></textarea>
      <div class="say"><input id="words" autocomplete="off" maxlength="600"><button id="draw"></button></div>
    </form>`
  const $ = id => root.querySelector(id)
  $('.room').classList.toggle('one', Boolean(begun))
  let canvas = $('canvas')
  const set = $('.set'), hint = $('.hint'), knob = $('.turner'), dots = [...root.querySelectorAll('.joint')], written = $('#words'), forModel = $('#prompt')
  $('h2').textContent = begun?.title ?? say('stage.title')
  for (const [id, key] of [['#all-back', 'all_back'], ['#undo', 'undo'], ['#put-away', 'away']]) $(id).textContent = say(`stage.${key}`)
  $('.shelf').setAttribute('aria-label', say('stage.shelf'))
  set.setAttribute('aria-label', say('stage.set'))
  knob.setAttribute('aria-label', say('stage.turn'))
  written.placeholder = begun?.words ?? say('stage.words')
  written.setAttribute('aria-label', written.placeholder)
  written.value = words
  forModel.setAttribute('aria-label', say('stage.prompt'))
  const showPrompt = text => { forModel.value = text; forModel.hidden = !text }
  showPrompt(prompt)
  dots.forEach(dot => dot.setAttribute('aria-label', say(`stage.joint.${dot.dataset.joint.split('_').at(-1)}`)))

  const setting = new Setting(given, () => later()), starts = given.starts ?? {}
  let now = structuredClone(given.stage), known = now, picked = begun ? given.stage.things.find(thing => thing.shape === 'figure')?.name ?? '' : given.picked ?? '', standing = [], visible = [], within = '', seeing = null, drawn = null, due = 0, gone = false, moved = false, saving = 0, busy = null, shaped = '', shoulder = ''
  const past = []

  const named = name => now.things.find(thing => thing.name === name)
  const one = name => standing.find(there => there.thing.name === name)

  /** Everything a hand does ends here. `held` names what the person takes for themselves. */
  function change(next, ...held) {
    now = { ...now, ...next, held: [...new Set([...(now.held ?? []), ...held])] }
    moved = hint.hidden = true
    later()
    clearTimeout(saving)
    saving = setTimeout(save, SLOW)
  }
  const changeThing = (name, values) => change({ things: now.things.map(thing => thing.name === name ? { ...thing, ...values } : thing) }, name)
  const changeJoints = (name, turns) => changeThing(name, { joints: { ...named(name).joints, ...turns } })
  const changeCamera = values => { shoulder = ''; change({ camera: { ...now.camera, ...values } }, ...Object.keys(values).map(name => `camera.${name}`)) }
  const changeLamp = values => change({ lamp: { ...now.lamp, ...values } }, ...Object.keys(values).map(name => `lamp.${name}`))
  const save = async () => {
    clearTimeout(saving)
    saving = 0
    known = await keep(now) ?? known
  }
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
    const thing = { name: count(say(`stage.shape.${shape}`)), shape, at, turn: around(shape === 'figure' ? facing + 15 : 0), ...(shape === 'figure' ? { build: 'woman', height: 1.65, pose: 'at_ease' } : { size: given.shapes[shape] }), ...(shape === 'wall' && { ...wallAt(at), window: WINDOW }), ...more }
    change({ things: [...now.things, thing] }, thing.name)
    pick(thing.name)
    return thing.name
  }

  /** A wall beside what one looks at closes that side, level with it so that its window lights it; any other stands behind it. */
  function wallAt(at) {
    const { looks_at: to } = now.camera, side = unit([seeing.eyes.right[0], 0, seeing.eyes.right[2]]), ahead = [side[2], 0, -side[0]], off = [at[0] - to[0], 0, at[1] - to[2]], facing = Math.round(looksFrom(now.camera)), aside = dot(off, side)
    if (Math.abs(aside) < Math.max(0.6, Math.abs(dot(off, ahead)))) return { at, turn: around(facing) }
    return { at: [0, 2].map(axis => round(to[axis] + side[axis] * aside - ahead[axis] * 0.3)), turn: around(facing - Math.sign(aside) * 90) }
  }

  /** A free place near the middle of the picture, for somebody seen from here. */
  function room(wide = 0.5) {
    const { looks_at: to } = now.camera, side = unit([seeing.eyes.right[0], 0, seeing.eyes.right[2]])
    const free = place => now.things.every(thing => thing.shape === 'wall' || Math.hypot(thing.at[0] - place[0], thing.at[1] - place[1]) > wide + (thing.size?.[0] ?? 0.4) / 2)
    const seen = place => { const [x, y] = seeing.spot([place[0], 1, place[1]]); return x > 0.08 && x < 0.92 && y > 0 && y < 1 && Math.hypot(place[0] - now.camera.at[0], place[1] - now.camera.at[1]) > 1.2 }
    const places = [0, 1, -1, 2, -2, 3, -3, 4].map(off => [round(to[0] + side[0] * off * 0.75), round(to[2] + side[2] * off * 0.75)])
    return places.find(place => free(place) && seen(place)) ?? places.find(free) ?? places[0]
  }

  /** Where a new thing stands on the floor whole in the picture, clear of everything and with nothing before it. The middle comes first, near before far. */
  function clearing(thing, camera = now.camera) {
    const seeing = new Seeing({ ...now, camera }), { eye, right, ahead } = seeing.eyes, flat = unit([ahead[0], 0, ahead[2]]), way = unit([right[0], 0, right[2]]), to = camera.looks_at
    const [wide, high, deep] = thing.size ?? [0.5, 1.65, 0.5], far = Math.max(Math.hypot(to[0] - eye[0], to[2] - eye[2]), 0.8), radius = Math.hypot(wide, deep) / 2
    const reach = one => one.figure ? 0.3 : Math.hypot(one.thing.size[0], one.thing.size[2]) / 2, solid = standing.filter(one => one.thing.shape !== 'wall')
    let best = null
    for (const by of [1, 1.3, 1.7, 2.3, 3, 4]) for (const across of [0, -0.14, 0.14, -0.26, 0.26, -0.36, 0.36]) {
      const ahead_ = far * by, place = add(add([eye[0], 0, eye[2]], times(flat, ahead_)), times(way, across * now.size[0] / seeing.zoom * ahead_)), cost = by + Math.abs(across) * 2.5
      if (best && cost >= best.cost || ahead_ > 14 || solid.some(one => Math.hypot(one.foot[0] - place[0], one.foot[2] - place[2]) < reach(one) + radius + 0.05)) continue
      const corners = [-1, 1].flatMap(x => [-1, 1].flatMap(z => [0, high].map(y => seeing.spot([place[0] + x * wide / 2, y, place[2] + z * deep / 2]))))
      if (corners.some(([x, y, off]) => off < 0.3 || x < 0.04 || x > 0.96 || y < 0.04 || y > 0.96)) continue
      const hidden = [0.15, 0.5, 0.95].some(share => { const at = [place[0], high * share, place[2]], hit = seeing.hit(seeing.spot(at), visible, setting); return hit && hit.far < long(less(at, eye)) })
      if (!hidden) best = { cost, place }
    }
    return best?.place.map(value => round(value))
  }

  /**
   * Where a thing lands whose foot is at this place of the picture: on the top of what the hand is over, else on the floor. Nothing but
   * people goes behind something larger: it lands on top of that, where one sees it. `past` was in front of it from the beginning.
   */
  function landing(thing, spot, past, fresh = false) {
    const { eye } = seeing.eyes, person = thing.shape === 'figure', wall = thing.shape === 'wall', far = Math.max(long(less(now.camera.looks_at, eye)), 1)
    const others = standing.filter(one => !one.figure && one.thing.shape !== 'wall' && one.thing.name !== thing.name && !restsOn(one.thing, thing.name))
    let best = null
    for (const under of wall ? [] : others) {
      const high = under.foot[1] + under.thing.size[1], place = seeing.onLevel(spot, high), local = place && inside(under, place)
      if (!local || Math.abs(local[0]) > under.thing.size[0] / 2 || Math.abs(local[2]) > under.thing.size[2] / 2) continue
      if (!best || high > best.high) best = { high, place, under }
    }
    if (best) return { on: best.under, at: best.place }
    let place = seeing.onLevel(spot, 0)
    if (place && fresh && long(less(place, eye)) > Math.max(9, far * 2.5)) place = null
    const onto = hit => {
      const local = inside(hit.one, hit.place), edge = n => { const free = Math.max(hit.one.thing.size[n] - (thing.size?.[n] ?? 0.3), 0) / 2; return clamp(local[n], -free, free) }
      return { on: hit.one, at: outside(hit.one, [edge(0), hit.one.thing.size[1], edge(2)]) }
    }
    const solid = person || wall ? [] : others.filter(one => one.thing.name !== past), inWay = (at, to) => { const hit = seeing.hit(at, solid, setting); return hit && (!to || hit.far < long(less(to, eye)) - 0.05) ? hit : null }
    const hit = inWay(spot, place)
    if (hit) return onto(hit)
    if (!fresh) return place && { on: null, at: place }
    if (!place) { const way = seeing.way(spot), flat = unit([way[0], 0, way[2]]); const low = seeing.onLevel([spot[0], 0.86], 0), away = low ? clamp(Math.hypot(low[0] - eye[0], low[2] - eye[2]), far, 9) : far; place = [eye[0] + flat[0] * away, 0, eye[2] + flat[2] * away] }
    const middle = [place[0], (thing.size?.[1] ?? 1) * 0.6, place[2]], before = inWay(seeing.spot(middle), middle)
    return before ? onto(before) : { on: null, at: place }
  }

  function takeAway(name = picked) {
    if (!name) return
    remember()
    change({ things: now.things.filter(thing => thing.name !== name).map(thing => thing.on === name ? { ...thing, on: '' } : thing), held: (now.held ?? []).filter(held => held !== name) })
    pick('')
  }

  /** A camera inside a box would show nothing but its wall: the box is left out, and one is told. */
  function lookOut() {
    const around = aroundCamera(now, standing), names = around.map(one => one.thing.name).join(', ')
    visible = standing.filter(one => !around.includes(one))
    if (names) Object.assign(hint, { textContent: say('stage.inside', { what: names }), hidden: false })
    else if (within) hint.hidden = true
    within = names
  }

  const later = () => { due ||= requestAnimationFrame(() => { due = 0; paint() }) }

  function paint() {
    if (gone) return
    standing = setting.placed(now)
    seeing = new Seeing(now)
    lookOut()
    if (shaped !== `${now.size}`) { shaped = `${now.size}`; arrange() }
    set.style.setProperty('--shape', now.size[0] / now.size[1])
    const { width, height } = set.getBoundingClientRect()
    if (!width) return
    const scale = Math.min(devicePixelRatio, 1.5), wide = Math.round(width * scale), high = Math.round(height * scale)
    if (canvas.width !== wide || canvas.height !== high) Object.assign(canvas, { width: wide, height: high })
    drawn.draw(now, visible, picked)
    place()
    $('#all-back').hidden = !now.held?.length
    pieces.two.hidden = now.things.filter(thing => thing.shape === 'figure').length > 1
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
    const others = shown ? visible.filter(one => one !== here) : [], { eye } = seeing.eyes
    const seen = spot => { const hit = seeing.hit(seeing.spot(spot), others, setting); return !hit || hit.far > long(less(spot, eye)) - 0.05 }
    dots.forEach(dot => {
      const spot = shown && !(dot.dataset.joint === 'hips' && setting.sits(here.thing)) && handle(here, dot.dataset.joint)
      put(dot, spot && (busy || seen(spot)) ? at(spot) : null)
    })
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

  /** What fills the picture is ground to the hand, like a wall, until one has touched it. */
  const loose = one => one.thing.name === picked || one.thing.shape !== 'wall' && seeing.share(one, setting) < (one.figure ? 0.3 : 0.18)

  set.addEventListener('pointerdown', event => {
    hint.hidden = true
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
    const hit = event.button === 0 && !event.shiftKey ? seeing.hit(at, visible, setting) : null
    begin(hit && loose(hit.one) ? grasp(hit.one, event, at, true)
      : { kind: event.button === 2 || event.shiftKey ? 'shift' : 'around', id: event.pointerId, start: at, camera: now.camera, still: true, tapped: hit?.one.thing.name ?? '' })
  })

  function grasp(one, event, at, still) {
    const foot = seeing.spot(footOf(one)), before = seeing.hit(foot, standing.filter(other => other !== one), setting)
    return { kind: 'move', id: event.pointerId, name: one.thing.name, start: at, foot, still, past: still && before?.one.thing.name }
  }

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
      const hit = onButton ? null : seeing.hit(at, visible, setting)
      set.classList.toggle('over', Boolean(hit && loose(hit.one)))
    })
  }

  /** What is pushed stays under the hand: on the floor, or on the top of whatever the hand is over. */
  function move(at) {
    const spot = [busy.foot[0] + at[0] - busy.start[0], busy.foot[1] + at[1] - busy.start[1]], thing = named(busy.name)
    const land = landing(thing, spot, busy.past, busy.fresh)
    if (!land || Math.hypot(land.at[0] - now.camera.at[0], land.at[2] - now.camera.at[1]) > 30) return
    const at2 = [round(land.at[0]), round(land.at[2])]
    changeThing(thing.name, { on: land.on?.thing.name ?? '', at: land.on ? setting.spotOn(thing, land.on, at2) : at2, ...(busy.fresh && thing.shape === 'wall' && wallAt(at2)) })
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

  /** Over somebody's shoulder, towards whom they face, as `behind` in `stage/aiming.py`; past the arm that hides less of them. */
  function lookPast(name) {
    remember()
    const who = one(name), chest = joint(who, 'chest'), ahead = [who.frame[2], 0, who.frame[8]]
    const others = standing.filter(there => there !== who && there.figure).map(there => ({ there, off: less(joint(there, 'chest'), chest) })).filter(({ off }) => dot(off, ahead) > 0.2).sort((a, b) => long(a.off) - long(b.off))
    const off = others[0]?.off ?? times(ahead, 3), way = unit([off[0], 0, off[2]]), far = 0.95
    const [first, second] = [1, -1].map(side => {
      const aside = times([-way[2], 0, way[0]], side * (0.16 + 0.42 * far)), eye = add(add(chest, times(way, -far)), aside), to = add(add(chest, off), times(aside, -0.25))
      const camera = { ...now.camera, at: [round(eye[0]), round(eye[2])], height: round(joint(who, 'neck')[1] + 0.12), looks_at: to.map(value => round(value)) }, from = new Seeing({ ...now, camera })
      const hidden = !others.length ? 0 : ['head', 'chest', 'left_hand', 'right_hand'].filter(name => from.hit(from.spot(joint(others[0].there, name)), [who], setting)).length
      return { camera, hidden }
    })
    const { at, height, looks_at } = (second.hidden < first.hidden ? second : first).camera
    changeCamera({ at, height, looks_at })
    shoulder = name
    pick('')
  }

  /** Lower or higher, with the head of whom one looks at where it was in the picture: from low down one looks up at them. */
  function crane(height) {
    const camera = { ...now.camera, height }, people = standing.filter(one => one.figure).map(one => ({ head: add(joint(one, 'head'), [0, 0.09 * one.thing.height, 0]), spot: seeing.spot(joint(one, 'chest')) })).filter(({ spot }) => spot[2] > 0.3 && spot[0] > 0 && spot[0] < 1)
    const main = people.sort((a, b) => Math.abs(a.spot[0] - 0.5) - Math.abs(b.spot[0] - 0.5))[0]
    if (!main) return changeCamera({ height })
    const [, was] = seeing.spot(main.head), wanted = was > 0.03 && was < 0.7 ? was : 0.12, far = Math.max(Math.hypot(camera.looks_at[0] - camera.at[0], camera.looks_at[2] - camera.at[1]), 0.3)
    const aimed = pitch => ({ ...camera, looks_at: [camera.looks_at[0], round(height + Math.tan(pitch) * far), camera.looks_at[2]] })
    let [low, high] = [-1.3, 1.3]
    for (let n = 0; n < 22; n++) { const middle = (low + high) / 2, [, y, ahead] = new Seeing({ ...now, camera: aimed(middle) }).spot(main.head); if (ahead > 0.05 ? y < wanted : main.head[1] > height) low = middle; else high = middle }
    changeCamera({ height, looks_at: aimed((low + high) / 2).looks_at })
  }

  /** The lamp goes to where its light falls through this window onto whoever stands nearest. */
  function lightThrough(name) {
    remember()
    const wall = one(name), [, tall, sill] = wall.thing.window, from = outside(wall, [0, sill + tall * 0.5, 0])
    const people = standing.filter(there => there.figure).map(there => joint(there, 'chest')).sort((a, b) => long(less(a, from)) - long(less(b, from)))
    const way = unit(less(from, people[0] ?? now.camera.looks_at))
    changeLamp({ comes_from: Math.round(degrees(Math.atan2(way[0], way[2]))), height: Math.round(clamp(degrees(Math.asin(way[1])), 8, 65)) })
  }

  function shift(at) { slide(busy.camera, at[0] - busy.start[0], at[1] - busy.start[1]) }

  function slide(camera, across, down) {
    const { right, up } = seeing.eyes, far = long(less(camera.looks_at, [camera.at[0], camera.height, camera.at[1]])), by = far / seeing.zoom
    let off = add(times(right, -across * now.size[0] * by), times(up, down * now.size[1] * by))
    if (camera.height + off[1] < 0.05) off = [off[0], 0.05 - camera.height, off[2]]
    changeCamera({ at: [round(camera.at[0] + off[0]), round(camera.at[1] + off[2])], height: round(camera.height + off[1]), looks_at: add(camera.looks_at, off).map(value => round(value)) })
  }

  const walked = (by, { at, height, looks_at: to }) => {
    const off = less([at[0], height, at[1]], to), far = long(off), share = clamp(far * by, 0.35, 35) / far
    return { at: [round(to[0] + off[0] * share), round(to[2] + off[2] * share)], height: round(Math.max(0.05, to[1] + off[1] * share)) }
  }

  function nearer(by, camera = now.camera) {
    if (!busy && !saving) remember()
    changeCamera(walked(by, camera))
  }

  /** From too near nothing new could be seen whole: the camera goes back until it can. */
  function stepBack(thing) {
    for (const by of [1.3, 1.7, 2.2, 3, 4, 5.5, 8]) {
      const camera = walked(by, now.camera), free = clearing(thing, { ...now.camera, ...camera })
      if (free) return { camera, free }
    }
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
  const button = $('#draw')
  function pressed() {
    const { says, off } = press(lower.chosen().model)
    button.textContent = says
    button.disabled = Boolean(off) || drawing || !written.value.trim()
  }
  let drawing = false
  written.oninput = () => { showPrompt(''); pressed(); heard() }
  forModel.oninput = () => { if (!forModel.value.trim()) showPrompt(''); heard() }
  $('form').onsubmit = async event => {
    event.preventDefault()
    if (!written.value.trim()) return written.focus()
    clearTimeout(saving)
    saving = 0
    drawing = true
    pressed()
    await draw({ stage: now, words: written.value.trim(), prompt: forModel.value.trim(), ...lower.chosen() })
    drawing = false
    if (!gone) pressed()
  }

  /** While the hand turns the strength, what it does: one stage, drawn at five of them. */
  const STRENGTHS = [0, 25, 50, 75, 100], strengths = $('.strengths')
  let looking = 0
  function showStrength(value, model) {
    if (model !== 'anima') return
    if (!strengths.firstChild) strengths.append(...['stage', ...STRENGTHS].map(name => Object.assign(new Image(), { src: css(`strength/${name}.webp`), alt: '' })))
    const near = Math.round(value * 4)
    ;[...strengths.children].forEach((image, n) => image.classList.toggle('near', n === near + 1))
    strengths.hidden = false
    hint.hidden = true
    clearTimeout(looking)
    looking = setTimeout(() => { strengths.hidden = true }, 2500)
  }

  const lower = panel({
    element: $('.panel'), how: $('.how'), given, setting, say, strength, models, beside: begun?.beside, picturesFirst: Boolean(begun), more: more.map(({ say: words, act, told }) => ({ say: words, act: async () => { hint.textContent = told; hint.hidden = !told; await save(); if (!await act(now)) hint.hidden = true } })),
    remember, changeThing, changeCamera, changeLamp, change, takeAway, giveBack, pick, lookPast, lightThrough, crane, changed: () => pressed(), showStrength,
    pose: (name, id) => { remember(); changeThing(name, { pose: id, joints: {} }); if (shoulder !== name) return; standing = setting.placed(now); lookPast(name); pick(name); past.pop() },
    mirror: name => { remember(); changeThing(name, { joints: mirrored(setting.turnsOf(named(name))) }) },
    fromPicture: takePose && fromPicture,
    small: (thing, canvas, camera) => picture(thing, canvas, camera)
  })

  async function fromPicture(name, file) {
    tell('stage.taking')
    const found = await takePose(file)
    tell('')
    if (!found || !named(name)) return
    remember()
    changeThing(name, { pose: found.pose, joints: found.joints, turn: around(Math.round(looksFrom(now.camera) + found.turn)) })
  }

  /** One thing alone, small, on a slip of paper: for the shelf and the poses. */
  function picture(thing, target, { from = 25, height = 1.25 } = {}) {
    const [wide, high] = [target.width, target.height], a = from * Math.PI / 180
    const [there] = setting.placed({ things: [{ ...thing, at: [0, 0], on: '', up: 0 }] })
    let low = Infinity, top = -Infinity, broad = 0
    const { points } = there.figure ?? setting.shape(thing)
    for (let n = 1; n < points.length; n += 3) { low = Math.min(low, points[n]); top = Math.max(top, points[n]); const [x, , z] = turn(there.frame, [points[n - 1], 0, points[n + 1]]); broad = Math.max(broad, Math.abs(x * Math.cos(a) - z * Math.sin(a)) * 2) }
    const middle = (low + top) / 2 + there.foot[1], far = Math.max((top - low) * 1.06, broad * 1.06 * high / wide) * 85 / 36 * Math.max(wide, high) / high
    const small = { size: [wide, high], camera: { at: [Math.sin(a) * far, Math.cos(a) * far], height: middle + far * 0.16 * height, lens: 85, looks_at: [0, middle, 0] }, lamp: { comes_from: -50, height: 50, strength: 0.7 } }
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
  const pieces = shelf({ element: $('.shelf'), pieces: begun && ['figure', 'two'], set, given, say, picture, put: (shape, event) => put(shape, event) })

  /** From the shelf: a touch puts it into the middle, a pull takes it along onto the stage. */
  function put(shape, event) {
    if (shape === 'two') return talkTogether()
    const size = given.shapes[shape], of = { name: '', shape, size }
    if (!event && shape === 'wall') return add_(shape, behind())
    if (!event) {
      const person = shape === 'figure', free = clearing(person ? {} : of), back = !free && stepBack(person ? {} : of), spot = free || back?.free
      if (spot) { const name = add_(shape, [spot[0], spot[2]]); if (back) changeCamera(back.camera); return name }
      if (person) return add_(shape, room())
      const [x, z] = room(size[0] / 2 + 0.2), [across, down] = seeing.spot([x, 0, z]), land = landing(of, [clamp(across, 0.12, 0.88), clamp(down, 0.12, 0.88)], '', true)
      return add_(shape, [round(land.at[0]), round(land.at[2])], land.on ? { on: land.on.thing.name } : {})
    }
    const at = where(event)
    if (at[0] < 0 || at[0] > 1 || at[1] < 0 || at[1] > 1) return
    const land = landing(of, at, '', true), name = add_(shape, [round(land.at[0]), round(land.at[2])], land.on ? { on: land.on.thing.name } : {})
    standing = setting.placed(now)
    touches.set(event.pointerId, [event.clientX, event.clientY])
    set.setPointerCapture(event.pointerId)
    begin({ ...grasp(one(name), event, at, false), foot: at, fresh: true })
    past.pop()
  }

  /** Two who talk: the one who is there already gets company. */
  function talkTogether() {
    remember()
    const steps = past.length, pair = given.pairs.talking, facing = looksFrom(now.camera), a = facing * Math.PI / 180, frame = [Math.cos(a), 0, Math.sin(a), 0, 1, 0, -Math.sin(a), 0, Math.cos(a)]
    const alone = now.things.filter(thing => thing.shape === 'figure')[0], [x, z] = alone?.at ?? room(0.9)
    const spot = person => { const off = turn(frame, [person.at[0], 0, person.at[1]]); return [round(x + off[0]), round(z + off[2])] }
    pair.forEach((person, n) => {
      const how = { at: spot(person), on: '', pose: person.pose, joints: {}, turn: around(Math.round(person.turn + facing)) }
      if (!n && alone) changeThing(alone.name, how)
      else add_('figure', [x, z], { ...how, build: n ? 'man' : 'woman', height: n ? 1.78 : 1.65 })
    })
    past.length = steps
  }

  const behind = () => { const { at, looks_at: to } = now.camera, away = unit([to[0] - at[0], 0, to[2] - at[1]]); return [round(to[0] + away[0] * 1.8), round(to[2] + away[2] * 1.8)] }

  /** The hands' part lies under the picture or beside it, whichever leaves the picture larger. */
  function arrange() {
    const box = $('.room').getBoundingClientRect(), shape = now.size[0] / now.size[1]
    const fits = (wide, high) => high < 120 ? 0 : Math.min(wide, high * shape)
    const beside = box.width > 620 && box.height > 600 && fits(box.width - 340, box.height - 168) > fits(box.width, box.height - 398)
    $('.room').classList.toggle('beside', beside)
  }
  const looks = new ResizeObserver(() => { arrange(); later() })
  looks.observe(set)
  looks.observe($('.room'))
  hint.textContent = say(begun ? 'stage.hint.pose' : now.things.some(({ shape }) => shape === 'solid') ? 'stage.hint.grey' : 'stage.hint')
  hint.hidden = Boolean(now.held?.length)
  host.leave = () => { if (!gone) { gone = true; if (saving) save(); drawn?.away() } }
  host.said = () => ({ stage: now, words: written.value.trim(), prompt: forModel.value.trim(), model: lower.chosen().model })
  host.pressed = pressed
  /** A picture let fall here is meant for whoever is in the hand, or for the only one there. */
  host.poseFrom = file => {
    const people = now.things.filter(thing => thing.shape === 'figure'), who = people.find(({ name }) => name === picked) ?? (people.length === 1 && people[0])
    if (!who || !takePose || !/^image[/]/.test(file.type)) return false
    fromPicture(who.name, file)
    return true
  }
  /** What somebody else set meanwhile, such as the person's AI, with the words it wrote for the model. */
  host.take = (answer, words = '') => {
    if (words) showPrompt(words)
    moved = hint.hidden = true
    const before = known, going = busy && !busy.still
    known = structuredClone(answer.stage)
    // a step back takes away what the hand is doing, not what came meanwhile
    past.push(going ? joined(past.pop(), before, known) : now)
    $('#undo').disabled = false
    now = joined(now, before, known)
    Object.assign(starts, answer.starts)
    if (!named(picked)) picked = ''
    if (busy && !named(busy.name ?? picked) && !['around', 'shift', 'pinch'].includes(busy.kind)) { busy = null; set.classList.remove('busy') }
    if (!alike(now, known)) { clearTimeout(saving); saving = setTimeout(save, SLOW) }
    later()
  }
  new MutationObserver((_, watch) => { if (!host.isConnected) { watch.disconnect(); host.leave() } }).observe(document.documentElement, { childList: true, subtree: true })
  pressed()
  later()
  return host
}

const mirrored = turns => Object.fromEntries(Object.entries(turns).map(([name, value]) => name.startsWith('left_') ? [name.replace('left', 'right'), value] : name.startsWith('right_') ? [name.replace('right', 'left'), value] : [name, [value[0], -(value[1] ?? 0) || 0, -(value[2] ?? 0) || 0]]))

export { HAND }
