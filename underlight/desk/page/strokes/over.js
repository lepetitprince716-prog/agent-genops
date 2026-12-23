import { h } from '../dom.js'
import { ask } from '../server.js'
import { desk, nameOf } from '../state.js'
import { heed } from '../live.js'
import { own } from '../dials.js'
import { weighed } from './weigh.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('strokes.css', import.meta.url).href }))

const maps = new Map()
const keyOf = version => nameOf(desk.sheet.id, version.id) + version.picture

export const hasWeight = version => typeof version?.settings?.weight === 'number' && desk.cards.find(({ id }) => id === version.card)?.settings.some(({ id }) => id === 'weight')

async function load(version) {
  const { ok, result } = await ask('open_strokes', { sheet: desk.sheet.id, version: version.id })
  if (!ok) return null
  const image = await createImageBitmap(await (await fetch(result.strokes)).blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' })
  const canvas = new OffscreenCanvas(image.width, image.height), at = canvas.getContext('2d', { willReadFrequently: true })
  at.drawImage(image, 0, 0)
  return { ...result, map: at.getImageData(0, 0, image.width, image.height) }
}

/** The lines of a drawing as thick as the ruler says, over the picture as it was drawn, while the two differ. */
export function weighing(version) {
  const canvas = h('canvas', { class: 'weighed', hidden: true }), key = keyOf(version)
  let wanted = version.settings.weight, planned = false
  const paint = async () => {
    planned = false
    if (!maps.has(key)) { maps.clear(); maps.set(key, load(version).catch(() => null)) }
    const strokes = await maps.get(key)
    if (!strokes || wanted === version.settings.weight) return
    const { map } = strokes
    if (canvas.width !== map.width || canvas.height !== map.height) Object.assign(canvas, { width: map.width, height: map.height })
    canvas.getContext('2d').putImageData(new ImageData(weighed(map.data, { ...strokes, weight: wanted }), map.width, map.height), 0, 0)
    canvas.dataset.weight = wanted
    canvas.hidden = false
  }
  const end = heed(({ weight }) => {
    if (canvas.dataset.laid && !canvas.isConnected) return end()
    if (canvas.isConnected) canvas.dataset.laid = 1
    if (own()?.id !== version.id || !weight) return
    if (desk.turning && !maps.has(key)) maps.set(key, load(version).catch(() => null))
    if (wanted === weight.value) return
    wanted = weight.value
    if (wanted === version.settings.weight) canvas.hidden = true
    else if (!planned) { planned = true; requestAnimationFrame(paint) }
  })
  return canvas
}

/** While nothing but the weight is drawn anew the lines stay as the hand left them. */
export function stays(version, before) {
  const canvas = document.querySelector('.weighed:not([hidden])')
  const alike = ({ weight, ...others }) => JSON.stringify(others)
  return before && hasWeight(before) && canvas && Number(canvas.dataset.weight) === version.settings.weight && version.card === before.card && version.prompt === before.prompt && alike(version.settings) === alike(before.settings) ? canvas : null
}
