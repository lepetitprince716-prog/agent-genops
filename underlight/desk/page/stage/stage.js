import { add, around, back, clamp, column, degrees, dot, join, less, long, round, times, turn, unit } from './math.js'
import { drawer, Flat } from './draw.js'
import { reach, turnOf } from './figure.js'
import { alike, joined } from './joined.js'
import { panel } from './panel.js'
import { Places, walked } from './places.js'
import { Seeing } from './seeing.js'
import { HAND, Setting, aroundCamera, inside, joint, looksFrom, outside } from './setting.js'
import { shelf } from './shelf.js'
import { act, heading, look, penned, written as asWritten } from '../tool/tool.js'
import { composes } from '../dom.js'

const css = name => new URL(name, import.meta.url).href
const HANDLES = ['head', 'chest', 'hips', ...['left', 'right'].flatMap(side => ['elbow', 'hand', 'knee', 'foot'].map(limb => `${side}_${limb}`))]
const SLOW = 1200
const WINDOW = [1.2, 1.2, 0.9]

/**
 * A stage to set up by hand. Returns an element to put where the picture was.
 *
 * `given` is what `open_stage` answered; `given.picked` names who is in the hand from the beginning. `keep(stage)` writes down what was moved and answers with the stage that is written now, `draw({ stage, words, prompt, strength, model })` draws
 * from it, `away()` puts it away. `name` is what it is called on the envelope. `strength` is `{ value, held }`, how strictly the picture keeps to the stage, or nothing; the tested one lies with each of the models.
 * `models` is `{ all: [{ id, name }], now, held }`, `press(model)` what the one button says for it, `prompt` the words an AI wrote for the model.
 * `more` are further buttons, `{ say, act, told }`; `told` is shown while it goes on. `takePose(file)` answers the pose in a picture, or nothing.
 * `begun` is `{ words, beside }` for a card that is about one person: they are in the hand from the beginning, and `beside` is a picture whose pose they may take.
 * `heard()` is called when the sentence changes, or the words for the model under it.
 */
export function stage({ given, words = '', prompt = '', strength = null, models = null, name: title, say, keep, draw, away, press, heard = () => {}, more = [], takePose = null, begun = null }) {
  const host = document.createElement('div'), root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    ${look}<link rel="stylesheet" href="${css('../knobs/knobs.css')}"><link rel="stylesheet" href="${css('../lamp/lamp.css')}"><link rel="stylesheet" href="${css('stage.css')}">
    <form class="room">
      <div class="shelf" role="group"></div>
      <div class="view"><div class="set" tabindex="0" role="application"><canvas></canvas>
        <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none"><path class="ring"/></svg><button type="button" class="turner" tabindex="-1" hidden></button>
        ${HANDLES.map(name => `<button type="button" class="joint" data-joint="${name}" tabindex="-1" hidden></button>`).join('')}
        <div class="strengths" aria-hidden="true" hidden></div></div><p class="hint" role="status"></p></div>
      <div class="panel"></div>
      <textarea id="prompt" lang="en" rows="2" spellcheck="false" hidden></textarea>
      <label class="slip"><textarea id="words" rows="1" maxlength="600"></textarea></label>
      <div class="foot"><div class="how"></div><button id="draw" class="key"></button></div>
    </form>`
  const $ = id => root.querySelector(id)
  $('.room').classList.toggle('one', Boolean(begun))
  $('.room').prepend(heading(title, () => leave(), say, act('pull', say('stage.all_back'), { id: 'all-back' }), act('undo', say('stage.undo'), { id: 'undo' })))
  $('.top h2').after($('.shelf'))
  $('.away').id = 'put-away'
  $('#all-back').hidden = true
  penned(root)
  let canvas = $('canvas')
  const set = $('.set'), hint = $('.hint'), knob = $('.turner'), dots = [...root.querySelectorAll('.joint')], written = $('#words'), forModel = $('#prompt')
  $('.shelf').setAttribute('aria-label', say('stage.shelf'))
  set.setAttribute('aria-label', say('stage.set'))
  knob.setAttribute('aria-label', say('stage.turn'))
  written.placeholder = begun?.words ?? say('stage.words')
  written.setAttribute('aria-label', written.placeholder)
  asWritten(written)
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

  const places = () => new Places({ stage: now, standing, visible, setting, seeing })

  /** Whoever stepped up or came to talk is seen with the head on. */
  function headroom(...names) {
    standing = setting.placed(now)
    const back = places().backFor(...names)
    if (back) changeCamera(back)
  }

  const tell = key => { hint.hidden = !key; hint.textContent = key ? say(key) : ''; placeHint() }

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
    const thing = { name: count(say(`stage.shape.${shape}`)), shape, at, turn: around(shape === 'figure' ? facing + 15 : 0), ...(shape === 'figure' ? { build: 'woman', height: 1.65, pose: 'at_ease' } : { size: given.shapes[shape] }), ...(shape === 'wall' && { ...places().wall(at), window: WINDOW }), ...more }
    change({ things: [...now.things, thing] }, thing.name)
    pick(thing.name)
    return thing.name
  }

  function takeAway(name = picked) {
    if (!name) return
    remember()
    change({ things: now.things.filter(thing => thing.name !== name).map(thing => thing.on === name ? { ...thing, on: '' } : thing), held: (now.held ?? []).filter(held => held !== name) })
    pick('')
  }

  /** A camera inside a box would show nothing but its wall: the box is left out, and one is told. */
  function lookOut() {
    const around = aroundCamera(now, standing), names = around.map(one => one.thing.name).join(say('words.between'))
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
    const own = Boolean(now.held?.includes(picked))
    set.classList.toggle('own', own)
    drawn.draw(now, visible, picked, { own })
    place()
    $('#all-back').hidden = !(begun ? now.held?.some(name => name in starts) : now.held?.length)
    lower.show({ stage: now, picked: named(picked), standing, starts })
  }

  /** What to do lies over the picture: above a person's head where there is room for it, else at the bottom. It may be wider than a small picture. */
  function placeHint(here) {
    if (hint.hidden) return
    const frame = set.getBoundingClientRect(), view = $('.view').getBoundingClientRect(), high = here && seeing.spot(add(here.foot, [0, here.thing.height * 1.03, 0]))[1] * frame.height > hint.offsetHeight + 20
    hint.style.top = `${high ? frame.top - view.top + 14 : frame.bottom - view.top - hint.offsetHeight - 14}px`
  }

  /** The dots on the joints and the ring on the floor. */
  function place() {
    const here = one(picked), person = here?.figure
    placeHint(begun && person && here)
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
    return { kind: 'move', id: event.pointerId, name: one.thing.name, start: at, foot, still, whole: one.figure && seeing.spot(joint(one, 'head'))[1] > 0, past: still && before?.one.thing.name !== one.thing.on && before?.one.thing.name }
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
    else if (was.whole && named(was.name)?.on) headroom(was.name)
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
    const land = places().landing(thing, spot, busy.past, busy.fresh)
    if (!land || Math.hypot(land.at[0] - now.camera.at[0], land.at[2] - now.camera.at[1]) > 30) return
    const at2 = [round(land.at[0]), round(land.at[2])]
    changeThing(thing.name, { on: land.on?.thing.name ?? '', at: land.on && land.on.thing.shape !== 'stairs' ? setting.spotOn(thing, land.on, at2) : at2, ...(busy.fresh && thing.shape === 'wall' && places().wall(at2)) })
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

  const crane = height => changeCamera(places().craned(height))

  function lightThrough(name) {
    remember()
    changeLamp(places().lampThrough(one(name)))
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
    changeCamera(walked(by, camera))
  }

  /** From too near nothing new could be seen whole: the camera goes back until it can. */
  function stepBack(thing) {
    for (const by of [1.3, 1.7, 2.2, 3, 4, 5.5, 8]) {
      const camera = walked(by, now.camera), stage = { ...now, camera: { ...now.camera, ...camera } }, free = new Places({ stage, standing, visible, setting }).clearing(thing)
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
    if (event.key.toLowerCase() === 'z' && (event.ctrlKey || event.metaKey) && !['INPUT', 'TEXTAREA'].includes(event.composedPath()[0].tagName)) { event.preventDefault(); undo() }
  })

  const leave = async () => { if (saving) await save(); away() }
  $('#undo').onclick = undo
  $('#all-back').onclick = () => giveBack()
  $('#undo').disabled = true
  const button = $('#draw')
  function pressed() {
    const { says, off } = press(lower.chosen().model)
    button.textContent = says
    button.disabled = Boolean(off) || drawing || !written.value.trim()
    $('.slip').classList.toggle('empty', !written.value)
  }
  let drawing = false
  written.oninput = () => { showPrompt(''); pressed(); heard() }
  written.onkeydown = event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); $('form').requestSubmit() } }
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
    small: all => pictures(all)
  })

  async function fromPicture(name, file) {
    tell('stage.taking')
    const found = await takePose(file)
    tell('')
    if (!found || !named(name)) return
    remember()
    changeThing(name, { pose: found.pose, joints: found.joints, turn: around(Math.round(looksFrom(now.camera) + found.turn)) })
  }

  /** One thing alone, small and on nothing: for the shelf and the poses. */
  const picture = (thing, target, camera) => pictures([[thing, target, camera]])

  /** Several of one size are drawn beside each other and fetched together: to fetch one waits until the graphics card is done with all before it. */
  function pictures(all) {
    const { width: wide, height: high } = all[0][1]
    if (canvas.width < wide || canvas.height < high) Object.assign(canvas, { width: Math.max(canvas.width, wide), height: Math.max(canvas.height, high) })
    const across = Math.floor(canvas.width / wide), room = across * Math.floor(canvas.height / high)
    for (let from = 0; from < all.length; from += room) {
      const lying = all.slice(from, from + room).map(([thing, target, camera], n) => ({ thing, target, camera, left: n % across * wide, low: Math.floor(n / across) * high }))
      for (const { thing, camera, left, low } of lying) drawSmall(thing, [left, low, wide, high], camera)
      for (const { target, left, low } of lying) {
        const pen = target.getContext('2d')
        pen.clearRect(0, 0, wide, high)
        pen.drawImage(canvas, left, canvas.height - low - high, wide, high, 0, 0, wide, high)
      }
    }
    later()
  }

  function drawSmall(thing, box, { from = 25, height = 1.25 } = {}) {
    const [, , wide, high] = box, a = from * Math.PI / 180
    const [there] = setting.placed({ things: [{ ...thing, at: [0, 0], on: '', up: 0 }] })
    let low = Infinity, top = -Infinity, broad = 0
    const { points } = there.figure ?? setting.shape(thing)
    for (let n = 1; n < points.length; n += 3) { low = Math.min(low, points[n]); top = Math.max(top, points[n]); const [x, , z] = turn(there.frame, [points[n - 1], 0, points[n + 1]]); broad = Math.max(broad, Math.abs(x * Math.cos(a) - z * Math.sin(a)) * 2) }
    const middle = (low + top) / 2 + there.foot[1], far = Math.max((top - low) * 1.06, broad * 1.06 * high / wide) * 85 / 36 * Math.max(wide, high) / high
    const small = { size: [wide, high], camera: { at: [Math.sin(a) * far, Math.cos(a) * far], height: middle + far * 0.16 * height, lens: 85, looks_at: [0, middle, 0] }, lamp: { comes_from: -50, height: 50, strength: 0.7 } }
    drawn.draw(small, [there], '', { bare: true, box })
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
    if (!event && shape === 'wall') return add_(shape, places().closing(size))
    if (!event) {
      const person = shape === 'figure', free = places().clearing(person ? {} : of, person ? company() : null), back = !free && stepBack(person ? {} : of), spot = free || back?.free
      if (spot) { const name = add_(shape, [spot[0], spot[2]], person ? turnedTo([spot[0], spot[2]]) : {}); if (back) changeCamera(back.camera); return name }
      if (person) return add_(shape, places().room())
      const [x, z] = places().room(size[0] / 2 + 0.2), [across, down] = seeing.spot([x, 0, z]), land = places().landing(of, [clamp(across, 0.12, 0.88), clamp(down, 0.12, 0.88)], '', true)
      return add_(shape, [round(land.at[0]), round(land.at[2])], land.on ? { on: land.on.thing.name } : {})
    }
    const at = where(event)
    if (at[0] < 0 || at[0] > 1 || at[1] < 0 || at[1] > 1) return
    const land = places().landing(of, at, '', true), name = add_(shape, [round(land.at[0]), round(land.at[2])], land.on ? { on: land.on.thing.name } : {})
    standing = setting.placed(now)
    touches.set(event.pointerId, [event.clientX, event.clientY])
    set.setPointerCapture(event.pointerId)
    begin({ ...grasp(one(name), event, at, false), foot: at, fresh: true })
    past.pop()
  }

  const company = () => { const near = places().nearest([now.camera.looks_at[0], now.camera.looks_at[2]]); return one(picked)?.figure ? one(picked) : near }
  const turnedTo = at => { const near = places().nearest(at, '', 3); return near ? { turn: places().turnTo(at, near.thing.at) } : {} }

  /** Two who are there turn to each other where they are, and come near when they were far apart. Whoever sits goes on sitting. */
  function talkToEachOther(first, second) {
    const { at } = first.thing, off = [second.thing.at[0] - at[0], second.thing.at[1] - at[1]], away = Math.hypot(...off), near = away > 2.4 && !second.thing.on ? [round(at[0] + off[0] / away * 1.1), round(at[1] + off[1] / away * 1.1)] : second.thing.at
    const how = ({ thing }, at, to, pose) => {
      const next = { ...thing, at, turn: places().turnTo(at, to) }
      if (!setting.sits(thing)) return { ...next, pose, joints: {} }
      const under = one(thing.on)
      return under && under.thing.shape !== 'stairs' ? { ...next, at: setting.spotOn(next, under, at) } : next
    }
    const made = [how(first, at, near, given.pairs.talking[0].pose), how(second, near, at, given.pairs.talking[1].pose)]
    change({ things: now.things.map(thing => made.find(({ name }) => name === thing.name) ?? thing) }, ...made.map(({ name }) => name))
    headroom(...made.map(({ name }) => name))
  }

  /** Two who talk: the one who is there already gets company. */
  function talkTogether() {
    remember()
    const there = standing.filter(one => one.figure), first = there.find(({ thing }) => thing.name === picked) ?? there[0], second = first && places().nearest(first.thing.at, first.thing.name)
    if (second) return talkToEachOther(first, second)
    const steps = past.length, pair = given.pairs.talking, facing = looksFrom(now.camera), a = facing * Math.PI / 180, frame = [Math.cos(a), 0, Math.sin(a), 0, 1, 0, -Math.sin(a), 0, Math.cos(a)]
    const alone = now.things.filter(thing => thing.shape === 'figure')[0], [x, z] = alone?.at ?? places().room(0.9)
    if (alone?.on) {
      const beside = places().clearing({}, one(alone.name)), name = add_('figure', beside ? [beside[0], beside[2]] : places().room(), { build: 'man', height: 1.78 })
      standing = setting.placed(now)
      talkToEachOther(one(alone.name), one(name))
      past.length = steps
      return
    }
    const spot = person => { const off = turn(frame, [person.at[0], 0, person.at[1]]); return [round(x + off[0]), round(z + off[2])] }
    pair.forEach((person, n) => {
      const how = { at: spot(person), on: '', pose: person.pose, joints: {}, turn: around(Math.round(person.turn + facing)) }
      if (!n && alone) changeThing(alone.name, how)
      else add_('figure', [x, z], { ...how, build: n ? 'man' : 'woman', height: n ? 1.78 : 1.65 })
    })
    headroom(...now.things.filter(thing => thing.shape === 'figure').map(({ name }) => name))
    past.length = steps
  }

  /** The hands' part lies under the picture or beside it, whichever leaves the picture larger. */
  function arrange() {
    const box = $('.room').getBoundingClientRect(), shape = now.size[0] / now.size[1]
    const fits = (wide, high) => high < 120 ? 0 : Math.min(wide, high * shape)
    const beside = box.width > 620 && fits(box.width - 340, box.height - 168) > fits(box.width, box.height - 398)
    $('.room').classList.toggle('beside', beside)
    // on a phone how it is drawn goes by with the other values
    const how = $('.how'), place = $(box.width > 640 ? '.foot' : '.panel')
    if (how.parentElement !== place) place === $('.foot') ? place.prepend(how) : place.append(how)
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
