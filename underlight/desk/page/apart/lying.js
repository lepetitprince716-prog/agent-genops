import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk } from '../state.js'
import { act } from '../actions.js'
import { act as sign } from '../sign.js'
import { feeler } from './lifting.js'

const PULLS = 4, SOLID = 60, STEP = .02
const seen = new Set(), pushed = {}
const still = matchMedia('(prefers-reduced-motion: reduce)')

export const isApart = version => version?.state === 'done' && version.card === 'into_layers' && version.pieces.some(({ file }) => file.toLowerCase().endsWith('.psd'))

/** The picture lies there as its layers. Each can be pushed aside, and what is behind it shows. Two touches on one lay it back. */
export function layersOver(version, whole) {
  const place = h('div', { class: 'lying' }, whole), key = `${desk.sheet.id} ${version.id}`, away = pushed[key] ??= {}
  let layers = []

  function lie(layer) {
    const [x, y] = away[layer.name] ?? [0, 0]
    layer.element.style.translate = `${x / layer.box[2] * 100}% ${y / layer.box[3] * 100}%`
    layer.element.classList.toggle('off', Boolean(x || y))
    place.classList.toggle('pushed', Object.keys(away).length > 0)
    dispatchEvent(new CustomEvent('underlight-layers', { detail: { key, pushed: Object.keys(away).length } }))
  }
  function push(layer, x, y) {
    if (Math.hypot(x, y) < .004) delete away[layer.name]
    else away[layer.name] = [x, y]
    lie(layer)
  }
  place.addEventListener('lay-back', () => { for (const layer of layers) { delete away[layer.name]; layer.element.classList.add('glides'); lie(layer) } })

  ask('take_layers', { sheet: desk.sheet.id, version: version.id }).then(async answer => {
    if (!answer.ok) return act('take_layers', { sheet: desk.sheet.id, version: version.id })
    const [ground, ...rest] = answer.result.layers, things = rest.filter(({ blend }) => !blend), light = rest.filter(({ blend }) => blend)
    const image = ({ box, picture, name }) => h('img', { src: picture, alt: name, draggable: 'false', style: `left: ${box[0] * 100}%; top: ${box[1] * 100}%; width: ${box[2] * 100}%; height: ${box[3] * 100}%` })
    layers = things.map(layer => {
      const element = h('div', { class: 'layer', tabindex: '0', role: 'group', 'aria-label': say('apart.push', { name: layer.name }), style: `left: ${layer.box[0] * 100}%; top: ${layer.box[1] * 100}%; width: ${layer.box[2] * 100}%; height: ${layer.box[3] * 100}%`, onkeydown: event => {
        const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key], [x, y] = away[layer.name] ?? [0, 0]
        if (event.key === 'Escape' || event.key === 'Home') push(its, 0, 0)
        else if (way) push(its, x + way[0] * STEP, y + way[1] * STEP)
        else return
        event.preventDefault()
        event.stopPropagation()
      } }, h('img', { src: layer.picture, alt: '', draggable: 'false' }), h('b', {}, layer.name))
      const its = { ...layer, element, solid: feeler(layer.picture) }
      return its
    })
    const below = image(ground)
    const shone = light.map(layer => { const one = image(layer); one.className = `lit ${layer.blend}`; return one })
    const all = [below, ...layers.map(({ element }) => element.firstChild), ...shone]
    await Promise.all(all.map(one => one.decode?.().catch(() => {})))
    if (!place.isConnected) return
    place.append(h('div', { class: 'ground' }, below), ...layers.map(({ element }) => element), ...shone)
    layers.forEach(lie)
    place.classList.add('ready')
    if (!seen.has(key) && !still.matches) { seen.add(key); place.classList.add('breathes'); setTimeout(() => place.classList.remove('breathes'), 1800) }
  })

  const under = event => {
    const box = place.getBoundingClientRect()
    return [...layers].reverse().find(({ box: [left, top, wide, high], name, solid }) => {
      const [x, y] = away[name] ?? [0, 0]
      return solid(((event.clientX - box.left) / box.width - left - x) / wide, ((event.clientY - box.top) / box.height - top - y) / high) > SOLID
    })
  }
  place.onpointermove = event => { const layer = under(event); for (const one of layers) one.element.classList.toggle('near', one === layer); place.classList.toggle('takes', Boolean(layer)) }
  place.onpointerleave = () => { for (const one of layers) one.element.classList.remove('near') }
  place.onpointerdown = event => {
    const layer = !event.button && under(event)
    if (!layer) return
    event.preventDefault()
    place.setPointerCapture(event.pointerId)
    layer.element.focus({ preventScroll: true, focusVisible: false })
    layer.element.classList.remove('glides')
    const { width, height } = place.getBoundingClientRect(), [x, y] = away[layer.name] ?? [0, 0]
    let pulled = false
    const move = to => {
      pulled ||= Math.hypot(to.clientX - event.clientX, to.clientY - event.clientY) > PULLS
      if (pulled) push(layer, x + (to.clientX - event.clientX) / width, y + (to.clientY - event.clientY) / height)
    }
    const end = () => { place.removeEventListener('pointermove', move); place.removeEventListener('pointerup', end); place.removeEventListener('pointercancel', end) }
    place.addEventListener('pointermove', move)
    place.addEventListener('pointerup', end)
    place.addEventListener('pointercancel', end)
  }
  place.ondblclick = event => { const layer = under(event); if (layer) { layer.element.classList.add('glides'); push(layer, 0, 0) } }
  // a click would open the picture in a window of its own
  place.onclick = event => { if (place.classList.contains('ready')) event.preventDefault() }
  return place
}

/** Under the picture: what to do with the layers, and the file that holds them. */
export function layersTold(version) {
  const key = `${desk.sheet.id} ${version.id}`, said = h('span', { class: 'quiet', role: 'status' })
  const back = sign('undo', say('apart.back'), { onclick: () => document.querySelector('.lying')?.dispatchEvent(new Event('lay-back')) })
  const save = sign('save', say('apart.save'), { onclick: async () => {
    save.disabled = true
    const kept = await act('save_as', { sheet: desk.sheet.id, version: version.id, place: 'layers' })
    save.disabled = false
    if (kept) said.replaceChildren(h('button', { type: 'button', class: 'act', onclick: () => act('show_saved', { file: kept.file ?? kept.files?.[0] }) }, h('span', {}, say('apart.saved'))))
  } })
  const tell = count => { back.hidden = !count }
  tell(Object.keys(pushed[key] ?? {}).length)
  addEventListener('underlight-layers', ({ detail }) => { if (detail.key === key) tell(detail.pushed) })
  return h('div', { class: 'what-moved of-layers' }, h('p', {}, say('apart.try')), h('div', { class: 'acts' }, said, back, save))
}
