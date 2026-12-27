import { act as quiet } from '../sign.js'
import { slim as ruler } from '../knobs/slim.js'
import { plan } from './plan.js'
import { around } from './math.js'
import { looksFrom } from './setting.js'

const SIZES = { wide: [1216, 832], square: [1024, 1024], tall: [832, 1216] }
const AROUND = ['front', 'front_right', 'right', 'back_right', 'back', 'back_left', 'left', 'front_left']
const BETWEEN = 12

/** How somebody stands who was just put there. What differs from it was chosen. */
const NEW = { build: 'woman', pose: 'at_ease' }
const OPEN = { none: null, window: [1.2, 1.2, 0.9], door: [0.9, 2.05, 0] }

/** What lies under the stage: the camera and the lamp while nothing is picked, else what is picked. `how` holds what the stage itself does not show, how it is drawn. */
export function panel({ element, how, given, say, strength, models, beside, picturesFirst, more, remember, changeThing, changeCamera, changeLamp, change, takeAway, giveBack, pick, pose, lookPast, lightThrough, crane, mirror, fromPicture, changed, showStrength, small }) {
  const h = (tag, { text, act, ...given } = {}, ...inside) => {
    const made = document.createElement(tag)
    if (tag === 'button') made.type = 'button'
    if (text !== undefined) made.textContent = text
    if (act) made.onclick = act
    for (const [name, value] of Object.entries(given)) if (value !== false && value !== undefined) made.setAttribute(name, value === true ? '' : value)
    made.append(...inside.filter(Boolean))
    return made
  }
  const sign = path => Object.assign(document.createElement('template'), { innerHTML: `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>` }).content.firstChild
  const option = ({ class: kind = '', text, ...given }, ...inside) => h('button', { class: `opt ${kind}`, 'data-pen': 'ring', ...given }, ...inside, text !== undefined && h('span', { text }))
  let shown = null, turning = 0, strict = strength?.held ? strength.value : null, model = models?.held ? models.now : ''

  /** A turn of a ruler is one step back, however long the hand is on it. */
  function once() {
    if (!turning) remember()
    clearTimeout(turning)
    turning = setTimeout(() => { turning = 0 }, 700)
  }

  /** Yellow is what differs from the AI's. What the person put up themselves was never an AI's, so only its name is marked. */
  const measure = (key, low, high, unit, digits, read, write, names, sided) => {
    const one = ruler({
      name: say(`stage.${key}`, { where: '' }), back: say('stage.give_back'), low, high, unit, digits, sided,
      turned: value => { once(); write(value) }, letGo: () => giveBack(names())
    })
    const { element } = one
    return { element, show: state => {
      const value = read(state.stage, state.picked)
      if (value === undefined) return
      const was = before(state, names()[0], read), held = names().some(name => (state.stage.held ?? []).includes(name))
      one.set(value, was ?? value, held && (state.picked ? was !== undefined && was !== value : true))
    } }
  }
  /** Where the quiet dot lies: the value before the person took it. */
  function before({ stage, starts }, name, read) {
    if (!(name in starts)) return undefined
    const [part, word] = name.split('.')
    return word && (part === 'camera' || part === 'lamp') ? read({ ...stage, [part]: { ...stage[part], [word]: starts[name] } }) : starts[name] ? read(null, starts[name]) : undefined
  }
  const held = names => () => names
  const mine = () => [shown.picked?.name ?? '']

  // the camera and the lamp
  const above = h('div', { class: 'plan' }), map = plan({ element: above, say, remember, changeThing, changeCamera, changeLamp, pick })
  const camera = [
    measure('lens', 14, 135, 'mm', 0, stage => stage.camera.lens, lens => changeCamera({ lens: Math.round(lens) }), held(['camera.lens'])),
    measure('camera_height', 0.05, 4, 'm', 2, stage => stage.camera.height, crane, held(['camera.height'])),
    measure('lamp_from', -180, 180, '°', 0, stage => Math.round(around(stage.lamp.comes_from - looksFrom(stage.camera))), turn => changeLamp({ comes_from: around(Math.round(turn + looksFrom(shown.stage.camera))) }), held(['lamp.comes_from']), true),
    measure('lamp_height', 2, 89, '°', 0, stage => stage.lamp.height, height => changeLamp({ height: Math.round(height) }), held(['lamp.height']))
  ]
  const now = () => model || models.now, tested = () => models.all.find(({ id }) => id === now()).strength
  const strictly = strength && ruler({ name: say('stage.strength'), back: say('stage.give_back'), ends: [say('stage.strength.low'), say('stage.strength.high')], low: 0, high: 1, turned: value => { strict = value; strictly.set(value, tested(), true); showStrength(value, now()) }, letGo: () => { strict = null; strictly.set(tested()) } })
  strictly?.set(strength.value, tested(), strength.held)
  const kinds = models?.all.length > 1 && h('div', { class: 'choice kinds', role: 'group', 'aria-label': say('stage.kind') }, ...models.all.map(({ id, name }) => option({ 'data-model': id, text: name.replace(/\s*[（(].*$/, ''), title: name, act: () => { model = model === id ? '' : id; choose(); if (strict === null) strictly?.set(now() === models.now ? strength.value : tested(), tested()); changed() } })))
  const choose = () => { chosen([...kinds.children], ({ model: id }) => id === now()); kinds.classList.toggle('yours', Boolean(model)) }
  const shapes = h('div', { class: 'choice', role: 'group', 'aria-label': say('stage.size') }, h('span', { text: say('stage.size') }), ...Object.entries(SIZES).map(([name, size]) => option({ class: `paper ${name}`, 'data-size': size.join(' '), 'aria-label': say(`stage.size.${name}`), title: `${size[0]} × ${size[1]}`, act: () => { remember(); change({ size }, 'size') } }, h('i'))), h('output'))
  const scene = h('section', { class: 'scene' }, above, h('div', { class: 'rulers' }, ...camera.map(one => one.element)), h('div', { class: 'row' }, shapes, ...more.map(({ say: words, act }) => quiet('solid', words, { class: 'last', onclick: act }))))
  how.append(...[kinds, strictly?.element].filter(Boolean))

  // somebody
  const name = () => shown.picked.name
  const tile = (id, words, act, inside, given) => h('button', { 'data-pose': id, title: words, act, ...given }, inside, h('span', { text: words, 'data-pen': 'ring' }))
  const byPicture = fromPicture ? [
    tile('picture', say('stage.take_pose'), () => { file.name_ = name(); file.click() }, sign('M3.5 4.5h17v15h-17zM4 17l5-5.5 4 4 2.5-2.5 5 5M15.5 7.6a1.4 1.4 0 1 0 .01 0')),
    beside && tile('here', beside.say, () => fromPicture(name(), beside.of), h('img', { src: beside.src, alt: '' }))
  ] : []
  const poses = h('div', { class: 'poses', role: 'group', 'aria-label': say('stage.poses') },
    ...picturesFirst ? byPicture : [],
    ...Object.keys(given.poses).map(id => tile(id, say(`stage.pose.${id}`), () => pose(name(), id), h('canvas', { width: 136, height: 124 }))),
    tile('mirror', say('stage.mirror'), () => mirror(name()), sign('M12 4v16M8.5 7.5 3.5 17h5zM15.5 7.5l5 9.5h-5z')),
    ...picturesFirst ? [] : byPicture)
  // a wheel that only goes up and down reaches the poses beyond the edge too
  poses.addEventListener('wheel', event => {
    const was = poses.scrollLeft
    if (Math.abs(event.deltaX) < Math.abs(event.deltaY)) poses.scrollLeft += event.deltaY * (event.deltaMode ? 30 : 1)
    if (poses.scrollLeft !== was) event.preventDefault()
  }, { passive: false })
  const builds = h('div', { class: 'choice', role: 'group', 'aria-label': say('stage.build') }, ...['woman', 'man'].map(build => option({ 'data-build': build, text: say(`stage.build.${build}`), act: () => { remember(); changeThing(name(), { build }) } })))
  const height = measure('height', 0.8, 2.1, 'm', 2, (stage, thing) => thing?.height, value => changeThing(name(), { height: value }), mine)
  const file = h('input', { type: 'file', accept: '.png,.jpg,.jpeg,.webp', hidden: true })
  file.onchange = () => { const [chosen] = file.files; if (chosen) fromPicture(file.name_, chosen); file.value = '' }
  const label = () => h('button', { class: 'who', act: () => giveBack([name()]) }, h('span')), toScene = () => quiet('tune', say('stage.scene'), { class: 'last', onclick: () => pick('') })
  const [who, what] = [label(), label()], away = () => quiet('close', say('stage.take_away'), { onclick: () => takeAway() })
  const person = h('section', { class: 'person' }, h('div', { class: 'row' }, who, builds, height.element, quiet('image', say('stage.look_past'), { onclick: () => lookPast(name()) }), away(), toScene()), poses, file)

  // a thing
  const size = n => value => { const next = [...shown.picked.size]; next[n] = value; if (shown.picked.shape === 'ball') next.fill(value); if (shown.picked.shape === 'cylinder' && n === 0) next[2] = value; changeThing(name(), { size: next }) }
  const sizes = [['wide', 0], ['high', 1], ['deep', 2]].map(([key, n]) => measure(key, 0.05, 6, 'm', 2, (stage, thing) => thing?.size?.[n], size(n), mine))
  const up = measure('up', 0, 3, 'm', 2, (stage, thing) => thing && (thing.up ?? 0), value => changeThing(name(), { up: value }), mine)
  const opening = h('div', { class: 'choice', role: 'group', 'aria-label': say('stage.opening') }, ...Object.keys(OPEN).map(kind => option({ 'data-open': kind, text: say(`stage.opening.${kind}`), act: () => { remember(); changeThing(name(), { window: OPEN[kind] }) } })))
  const through = quiet('light', say('stage.light_through'), { onclick: () => lightThrough(name()) })
  const thing = h('section', { class: 'thing' }, h('div', { class: 'row' }, what, opening, through, away(), toScene()), h('div', { class: 'rulers' }, ...sizes.map(one => one.element), up.element))
  person.hidden = thing.hidden = true
  element.append(scene, person, thing)

  const chosen = (buttons, is) => buttons.forEach(button => button.setAttribute('aria-pressed', is(button.dataset)))
  if (kinds) choose()
  let drawnFor = ''

  function show(state) {
    shown = state
    const { stage, picked } = state, held = stage.held ?? [], somebody = picked?.shape === 'figure'
    scene.hidden = Boolean(picked)
    person.hidden = !somebody
    thing.hidden = !picked || somebody
    element.dataset.shows = picked ? somebody ? 'person' : 'thing' : 'scene'
    if (!picked) {
      map.show(state)
      camera.forEach(one => one.show(state))
      const from = (stage.lamp.comes_from - looksFrom(stage.camera) + 720) % 360
      camera[2].element.firstElementChild.textContent = say('stage.lamp_from', { where: say(`stage.from.${AROUND[Math.round(from / 45) % 8]}`) })
      chosen([...shapes.querySelectorAll('button')], ({ size }) => size === stage.size.join(' '))
      shapes.querySelector('output').textContent = stage.size.join(' × ')
      shapes.classList.toggle('yours', held.includes('size'))
      return
    }
    const mine = held.includes(picked.name), an_ais = mine && Boolean(state.starts[picked.name])
    for (const tag of [who, what]) { tag.firstChild.textContent = picked.name; tag.disabled = !an_ais; tag.classList.toggle('back', an_ais); tag.title = an_ais ? say('stage.give_back') : '' }
    if (somebody) {
      const first = state.starts[picked.name] ?? NEW
      height.show(state)
      builds.classList.toggle('yours', mine && picked.build !== first.build)
      poses.classList.toggle('yours', mine && picked.pose !== first.pose)
      chosen([...builds.children], ({ build }) => build === picked.build)
      const options = [...poses.querySelectorAll(':has(canvas)')]
      chosen(options, ({ pose }) => pose === picked.pose)
      if (drawnFor !== picked.build) { drawnFor = picked.build; portraits(options, picked.build) }
      return
    }
    ;[...sizes, up].forEach(one => one.show(state))
    sizes[1].element.hidden = picked.shape === 'ball'
    sizes[2].element.hidden = picked.shape === 'ball' || picked.shape === 'cylinder'
    opening.hidden = picked.shape !== 'wall'
    through.hidden = !picked.window
    opening.classList.toggle('yours', mine)
    chosen([...opening.children], ({ open }) => open === (!picked.window ? 'none' : picked.window[2] < 0.1 ? 'door' : 'window'))
  }

  /** As many at a time as fit between two pictures of the page, so that the hand never waits for them. */
  function portraits(options, build) {
    const next = n => {
      if (drawnFor !== build || !element.isConnected) return
      const began = performance.now()
      do small({ name: '', shape: 'figure', turn: 0, build, height: 1.7, pose: options[n].dataset.pose, joints: {} }, options[n].firstChild, { from: 28 })
      while (++n < options.length && performance.now() - began < BETWEEN)
      if (n < options.length) setTimeout(() => next(n))
    }
    setTimeout(() => next(0), 0)
  }

  return { show, chosen: () => ({ strength: strict, model }) }
}
