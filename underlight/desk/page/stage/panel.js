import { ruler } from '../lamp/ruler.js'
import { plan } from './plan.js'
import { looksFrom } from './setting.js'

const SIZES = { wide: [1216, 832], square: [1024, 1024], tall: [832, 1216] }
const AROUND = ['front', 'front_right', 'right', 'back_right', 'back', 'back_left', 'left', 'front_left']
const OPEN = { none: null, window: [1.2, 1.2, 0.9], door: [0.9, 2.05, 0] }

/** What lies under the stage: the camera and the lamp while nothing is picked, else what is picked. */
export function panel({ element, given, say, strength, models, more, remember, changeThing, changeCamera, changeLamp, change, takeAway, giveBack, pick, lookPast, mirror, fromPicture, small }) {
  const h = (tag, { text, act, ...given } = {}, ...inside) => {
    const made = document.createElement(tag)
    if (tag === 'button') made.type = 'button'
    if (text !== undefined) made.textContent = text
    if (act) made.onclick = act
    for (const [name, value] of Object.entries(given)) if (value !== false && value !== undefined) made.setAttribute(name, value === true ? '' : value)
    made.append(...inside.filter(Boolean))
    return made
  }
  let shown = null, turning = 0, strict = strength?.held ? strength.value : null, model = models?.held ? models.now : ''

  /** A turn of a ruler is one step back, however long the hand is on it. */
  function once() {
    if (!turning) remember()
    clearTimeout(turning)
    turning = setTimeout(() => { turning = 0 }, 700)
  }

  const measure = (key, low, high, unit, digits, read, write, names) => {
    const one = ruler({
      name: say(`stage.${key}`, { where: '' }), back: say('stage.give_back'), low, high, unit, digits,
      turned: value => { once(); write(value) }, letGo: () => giveBack(names())
    })
    return { element: one.element, show: state => { const value = read(state.stage, state.picked); if (value !== undefined) one.set(value, before(state, names()[0], read) ?? value, names().some(name => (state.stage.held ?? []).includes(name))) } }
  }
  /** Where the quiet dot lies: the value before the person took it. */
  function before({ starts }, name, read) {
    if (!(name in starts)) return undefined
    const [part, word] = name.split('.')
    return word && (part === 'camera' || part === 'lamp') ? starts[name] : starts[name] ? read(null, starts[name]) : undefined
  }
  const held = names => () => names
  const mine = () => [shown.picked?.name ?? '']

  // the camera and the lamp
  const above = h('div', { class: 'plan' }), map = plan({ element: above, say, remember, changeThing, changeCamera, changeLamp, pick })
  const camera = [
    measure('lens', 14, 135, 'mm', 0, stage => stage.camera.lens, lens => changeCamera({ lens: Math.round(lens) }), held(['camera.lens'])),
    measure('camera_height', 0.05, 4, 'm', 2, stage => stage.camera.height, height => changeCamera({ height }), held(['camera.height'])),
    measure('lamp_from', -180, 180, '°', 0, stage => stage.lamp.comes_from, turn => changeLamp({ comes_from: Math.round(turn) }), held(['lamp.comes_from'])),
    measure('lamp_height', 2, 89, '°', 0, stage => stage.lamp.height, height => changeLamp({ height: Math.round(height) }), held(['lamp.height']))
  ]
  const strictly = strength && ruler({ name: say('stage.strength'), back: say('stage.give_back'), ends: [say('stage.strength.low'), say('stage.strength.high')], low: 0, high: 1, turned: value => { strict = value; strictly.set(value, strength.given, true) }, letGo: () => { strict = null; strictly.set(strength.given) } })
  strictly?.set(strength.value, strength.given, strength.held)
  const kinds = models && h('div', { class: 'choice kinds', role: 'group', 'aria-label': say('stage.kind') }, ...models.all.map(({ id, name }) => h('button', { 'data-model': id, text: name.replace(/\s*[（(].*$/, ''), title: name, act: () => { model = model === id ? '' : id; choose() } })))
  const choose = () => { chosen([...kinds.children], ({ model: id }) => id === (model || models.now)); kinds.classList.toggle('yours', Boolean(model)) }
  const shapes = h('div', { class: 'choice', role: 'group', 'aria-label': say('stage.size') }, h('span', { text: say('stage.size') }), ...Object.entries(SIZES).map(([name, size]) => h('button', { class: `paper ${name}`, 'data-size': size.join(' '), 'aria-label': say(`stage.size.${name}`), title: `${size[0]} × ${size[1]}`, act: () => { remember(); change({ size }, 'size') } }, h('i'))), h('output'))
  const scene = h('section', { class: 'scene' }, above, h('div', { class: 'rulers' }, ...camera.map(one => one.element), strictly?.element, more.length && h('div', { class: 'row more' }, ...more.map(({ say: words, act }) => h('button', { text: words, act })))), h('div', { class: 'row' }, shapes, kinds))

  // somebody
  const name = () => shown.picked.name
  const poses = h('div', { class: 'poses', role: 'listbox', 'aria-label': say('stage.poses') }, ...Object.keys(given.poses).map(id => {
    const canvas = h('canvas', { width: 104, height: 128 })
    return h('button', { role: 'option', 'data-pose': id, 'aria-label': say(`stage.pose.${id}`), title: say(`stage.pose.${id}`), act: () => { remember(); changeThing(name(), { pose: id, joints: {} }) } }, canvas)
  }))
  const builds = h('div', { class: 'choice', role: 'group', 'aria-label': say('stage.build') }, ...['woman', 'man'].map(build => h('button', { 'data-build': build, text: say(`stage.build.${build}`), act: () => { remember(); changeThing(name(), { build }) } })))
  const height = measure('height', 0.8, 2.1, 'm', 2, (stage, thing) => thing?.height, value => changeThing(name(), { height: value }), mine)
  const file = h('input', { type: 'file', accept: '.png,.jpg,.jpeg,.webp', hidden: true })
  file.onchange = () => { const [chosen] = file.files; if (chosen) fromPicture(file.name_, chosen); file.value = '' }
  const label = () => h('button', { class: 'who', act: () => giveBack([name()]) })
  const [who, what] = [label(), label()]
  const person = h('section', { class: 'person' }, h('div', { class: 'row' }, who, builds, h('button', { text: say('stage.look_past'), act: () => lookPast(name()) }), h('button', { text: say('stage.take_away'), act: () => takeAway() }), h('button', { class: 'done', text: say('stage.camera_again'), act: () => pick('') })), poses, h('div', { class: 'row' }, h('div', { class: 'rulers one' }, height.element), h('button', { text: say('stage.mirror'), act: () => mirror(name()) }), fromPicture && h('button', { text: say('stage.take_pose'), act: () => { file.name_ = name(); file.click() } }), fromPicture && file))

  // a thing
  const size = n => value => { const next = [...shown.picked.size]; next[n] = value; if (shown.picked.shape === 'ball') next.fill(value); if (shown.picked.shape === 'cylinder' && n === 0) next[2] = value; changeThing(name(), { size: next }) }
  const sizes = [['wide', 0], ['high', 1], ['deep', 2]].map(([key, n]) => measure(key, 0.05, 6, 'm', 2, (stage, thing) => thing?.size?.[n], size(n), mine))
  const up = measure('up', 0, 3, 'm', 2, (stage, thing) => thing && (thing.up ?? 0), value => changeThing(name(), { up: value }), mine)
  const opening = h('div', { class: 'choice', role: 'group', 'aria-label': say('stage.opening') }, ...Object.keys(OPEN).map(kind => h('button', { 'data-open': kind, text: say(`stage.opening.${kind}`), act: () => { remember(); changeThing(name(), { window: OPEN[kind] }) } })))
  const thing = h('section', { class: 'thing' }, h('div', { class: 'row' }, what, opening, h('button', { text: say('stage.take_away'), act: () => takeAway() }), h('button', { class: 'done', text: say('stage.camera_again'), act: () => pick('') })), h('div', { class: 'rulers' }, ...sizes.map(one => one.element), up.element))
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
      const from = ((stage.lamp.comes_from - looksFrom(stage.camera)) % 360 + 360) % 360, name = say('stage.lamp_from', { where: say(`stage.from.${AROUND[Math.round(from / 45) % 8]}`) })
      camera[2].element.firstElementChild.textContent = name
      chosen([...shapes.querySelectorAll('button')], ({ size }) => size === stage.size.join(' '))
      shapes.querySelector('output').textContent = stage.size.join(' × ')
      shapes.classList.toggle('yours', held.includes('size'))
      return
    }
    for (const part of [person, thing]) part.classList.toggle('yours', held.includes(picked.name))
    for (const tag of [who, what]) { tag.textContent = picked.name; tag.disabled = !held.includes(picked.name); tag.classList.toggle('yours', held.includes(picked.name)); tag.title = held.includes(picked.name) ? say('stage.give_back') : '' }
    if (somebody) {
      height.show(state)
      chosen([...builds.children], ({ build }) => build === picked.build)
      const options = [...poses.children]
      options.forEach(option => option.setAttribute('aria-selected', option.dataset.pose === picked.pose))
      if (drawnFor !== picked.build) { drawnFor = picked.build; portraits(options, picked.build) }
      return
    }
    ;[...sizes, up].forEach(one => one.show(state))
    sizes[1].element.hidden = picked.shape === 'ball'
    sizes[2].element.hidden = picked.shape === 'ball' || picked.shape === 'cylinder'
    opening.hidden = picked.shape !== 'wall'
    chosen([...opening.children], ({ open }) => open === (!picked.window ? 'none' : picked.window[2] < 0.1 ? 'door' : 'window'))
  }

  /** A few at a time, so that the hand never waits for them. */
  function portraits(options, build) {
    const next = n => {
      if (drawnFor !== build || !element.isConnected) return
      for (const option of options.slice(n, n + 3)) small({ name: '', shape: 'figure', turn: 0, build, height: 1.7, pose: option.dataset.pose, joints: {} }, option.firstChild, { from: 28 })
      if (n + 3 < options.length) setTimeout(() => next(n + 3), 30)
    }
    setTimeout(() => next(0), 0)
  }

  return { show, chosen: () => ({ strength: strict, model }) }
}
