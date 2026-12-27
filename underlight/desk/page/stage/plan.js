import { clamp, round } from './math.js'
import { boxes } from './shapes.js'
import { looksFrom } from './setting.js'

const NS = 'http://www.w3.org/2000/svg', HALF = 100, SUN = 86

/** The stage from above, with the camera and the lamp on it: everything can be taken and pushed here too. */
export function plan({ element, say, remember, changeThing, changeCamera, changeLamp, pick }) {
  const svg = document.createElementNS(NS, 'svg')
  svg.setAttribute('viewBox', `${-HALF} ${-HALF} ${2 * HALF} ${2 * HALF}`)
  svg.setAttribute('role', 'img')
  svg.setAttribute('aria-label', say('stage.plan'))
  element.append(svg)
  let shown = null, scale = 20, middle = [0, 0], held = null

  const to = ([x, z]) => [(x - middle[0]) * scale, (z - middle[1]) * scale]
  const from = event => {
    const box = svg.getBoundingClientRect()
    return [((event.clientX - box.left) / box.width * 2 - 1) * HALF / scale + middle[0], ((event.clientY - box.top) / box.height * 2 - 1) * HALF / scale + middle[1]]
  }
  const draw = (tag, given, ...inside) => {
    const made = document.createElementNS(NS, tag)
    for (const [name, value] of Object.entries(given)) made.setAttribute(name, value)
    made.append(...inside)
    return made
  }

  function show(state) {
    shown = state
    const { stage, standing, picked } = state
    if (!held) {
      const spots = [stage.camera.at, ...stage.things.map(thing => thing.at)], xs = spots.map(spot => spot[0]), zs = spots.map(spot => spot[1])
      middle = [(Math.min(...xs) + Math.max(...xs)) / 2, (Math.min(...zs) + Math.max(...zs)) / 2]
      const reach = Math.max(...spots.map(spot => Math.hypot(spot[0] - middle[0], spot[1] - middle[1])), 1.2) + 0.5
      scale = 72 / reach
    }
    const order = [...standing].sort((a, b) => a.foot[1] - b.foot[1])
    svg.replaceChildren(draw('circle', { r: SUN, class: 'rim' }), sight(stage), ...order.map(one => thing(one, one.thing.name === picked?.name, (stage.held ?? []).includes(one.thing.name))), camera(stage), sun(stage))
  }

  function thing({ thing: { name, shape, turn, size, window, height }, foot }, on, mine) {
    const [x, y] = to([foot[0], foot[2]])
    const body = shape === 'figure'
      ? [draw('ellipse', { rx: Math.max(height * 0.15 * scale, 5), ry: Math.max(height * 0.085 * scale, 3) }), draw('path', { d: `M-3 ${Math.max(height * 0.07 * scale, 2)}L0 ${Math.max(height * 0.2 * scale, 7)}L3 ${Math.max(height * 0.07 * scale, 2)}Z` })]
      : shape === 'ball' || shape === 'cylinder' ? [draw('ellipse', { rx: Math.max(size[0] / 2 * scale, 3), ry: Math.max(size[2] / 2 * scale, 3) })]
        : (shape === 'wall' && window ? boxes(shape, [size[0], window[2] + 0.1, size[2]], [window[0], window[1], 0]) : [[0, 0, 0, size[0], 1, size[2]]]).map(([a, , b, wide, , deep]) => draw('rect', { x: (a - wide / 2) * scale, y: b * scale - Math.max(deep * scale, 3) / 2, width: wide * scale, height: Math.max(deep * scale, 3), rx: 1 }))
    const made = draw('g', { class: `thing ${shape === 'figure' ? 'person' : ''} ${on ? 'on' : ''} ${mine ? 'yours' : ''}`, transform: `translate(${x} ${y}) rotate(${-turn})`, 'data-name': name }, ...body)
    return made
  }

  function sight(stage) {
    const [x, y] = to(stage.camera.at), half = Math.atan(stage.size[0] / 2 / (stage.camera.lens / 36 * Math.max(...stage.size))) * 180 / Math.PI, turn = looksFrom(stage.camera)
    const long = 260, a = half * Math.PI / 180
    return draw('path', { class: 'sight', d: `M0 0L${-Math.tan(a) * long} ${-long}H${Math.tan(a) * long}Z`, transform: `translate(${x} ${y}) rotate(${-turn})` })
  }

  function camera(stage) {
    const [x, y] = to(stage.camera.at)
    return draw('g', { class: `camera ${(stage.held ?? []).includes('camera.at') ? 'yours' : ''}`, transform: `translate(${x} ${y}) rotate(${-looksFrom(stage.camera)})`, 'data-take': 'camera' }, draw('circle', { r: 15, class: 'grip' }), draw('path', { d: 'M-8 -3h16v11h-16zM-4 -3l1.5 -6h5L4 -3z' }))
  }

  function sun(stage) {
    const a = stage.lamp.comes_from * Math.PI / 180, [x, y] = [Math.sin(a) * SUN, Math.cos(a) * SUN]
    return draw('g', { class: `sun ${(stage.held ?? []).includes('lamp.comes_from') ? 'yours' : ''}`, 'data-take': 'sun', transform: `translate(${x} ${y})` }, draw('circle', { r: 15, class: 'grip' }), draw('circle', { r: 7.5 }), draw('path', { class: 'ray', d: `M${-Math.sin(a) * 12} ${-Math.cos(a) * 12}L${-Math.sin(a) * 30} ${-Math.cos(a) * 30}` }))
  }

  svg.onpointerdown = event => {
    if (event.button || held) return
    const target = event.target.closest('[data-name], [data-take]')
    if (!target) return pick('')
    event.preventDefault()
    svg.setPointerCapture(event.pointerId)
    const { take, name } = target.dataset, start = from(event)
    const thing = shown.stage.things.find(one => one.name === name)
    held = { id: event.pointerId, take, name, start: [event.clientX, event.clientY], off: take === 'camera' ? [shown.stage.camera.at[0] - start[0], shown.stage.camera.at[1] - start[1]] : thing ? [thing.at[0] - start[0], thing.at[1] - start[1]] : [0, 0] }
  }
  svg.onpointermove = event => {
    if (held?.id !== event.pointerId) return
    if (held.start) {
      if (Math.hypot(event.clientX - held.start[0], event.clientY - held.start[1]) < 3) return
      held.start = null
      remember()
    }
    const [x, z] = from(event)
    if (held.take === 'sun') return changeLamp({ comes_from: Math.round(Math.atan2(x - middle[0], z - middle[1]) * 180 / Math.PI) })
    const at = [clamp(x + held.off[0], -30, 30), clamp(z + held.off[1], -30, 30)].map(value => round(value))
    if (held.take === 'camera') return changeCamera({ at })
    const under = shown.standing.find(one => one.thing.name === shown.stage.things.find(thing => thing.name === held.name)?.on)
    changeThing(held.name, { at, ...(under && Math.hypot(at[0] - under.foot[0], at[1] - under.foot[2]) > Math.hypot(under.thing.size[0], under.thing.size[2]) / 2 && { on: '' }) })
  }
  // a push stays on the plan, so that the next one can follow; only a touch opens what was touched
  svg.onpointerup = svg.onpointercancel = event => {
    if (held?.id !== event.pointerId) return
    const { start, name } = held
    held = null
    if (start && name) return pick(name)
    show(shown)
  }
  return { show }
}
