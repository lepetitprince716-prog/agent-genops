import { pictureAt } from '../state.js'

const STEP = 160, WIDEST = 1400, MOST = 2560

/** As wide as the window can show it, in steps, so that the browser finds the same one again. */
export const largest = () => Math.min(MOST, Math.ceil(Math.min(document.getElementById('table').clientWidth, WIDEST) * devicePixelRatio / STEP) * STEP)
export const addressAt = (name, file, width, number, count) => `${pictureAt(name, file, width)}${count > 1 ? `&number=${number}` : ''}`

const asked = new Set()
/** Somebody reaches for this picture, or may look at it next: it is on its way before it is asked for. */
export function ahead(name, file, number, count) {
  const address = file && addressAt(name, file, largest(), number, count)
  if (!address || asked.has(address)) return
  asked.add(address)
  Object.assign(new Image(), { fetchPriority: 'low', src: address })
}
