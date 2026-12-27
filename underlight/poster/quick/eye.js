// Says when a view is finished: opened, everything it asked for is there, and nothing in it has changed since. `eye.wait()` gives that moment, on the clock of the page.
(() => {
const eye = window.eye = { asked: 0, answered: 0, changed: 0, went: [], roots: [] }
const QUIET = 250, LONGEST = 15000
const watched = { childList: true, subtree: true, characterData: true, attributes: true, attributeOldValue: true, attributeFilter: ['src', 'hidden'] }
const isSeen = place => Boolean((place.host ?? (place.nodeType === Node.ELEMENT_NODE ? place : place.parentElement))?.checkVisibility({ visibilityProperty: true }))
// what is written once more as it was, or into something nobody sees, is no change
const looks = new MutationObserver(all => {
  if (all.some(({ type, target, attributeName, oldValue }) => type === 'attributes' ? oldValue !== target.getAttribute(attributeName) && (attributeName === 'hidden' || isSeen(target)) : isSeen(target))) eye.changed = performance.now()
})
const watch = root => { eye.roots.push(root); looks.observe(root, watched) }
watch(document)
const { attachShadow } = Element.prototype, { fetch } = window
Element.prototype.attachShadow = function (given) { const root = attachShadow.call(this, given); watch(root); return root }
const { drawImage } = CanvasRenderingContext2D.prototype
CanvasRenderingContext2D.prototype.drawImage = function (...given) { if (isSeen(this.canvas)) eye.changed = performance.now(); return drawImage.apply(this, given) }
window.fetch = async (...given) => {
  eye.asked++
  try { return await fetch(...given) } finally { setTimeout(() => { eye.asked--; eye.answered = performance.now() }) }
}
const all = css => eye.roots.flatMap(root => root.isConnected ? [...root.querySelectorAll(css)] : [])
const inSight = one => {
  const { left, top, right, bottom, width } = one.getBoundingClientRect()
  return width > 0 && right > 0 && bottom > 0 && left < innerWidth && top < innerHeight && one.checkVisibility()
}
const still = () => !document.body?.matches('.opening') && document.readyState === 'complete' && document.fonts.status === 'loaded'
  && all('link[rel=stylesheet]').every(link => link.sheet) && all('img').every(image => image.complete || !inSight(image))
const frame = () => new Promise(done => requestAnimationFrame(() => { const { port1, port2 } = new MessageChannel(); port1.onmessage = done; port2.postMessage(0) }))

eye.wait = async () => {
  const began = performance.now(), { responseStatus } = performance.getEntriesByType('navigation')[0]
  if (responseStatus !== 200) throw new Error(`the page answered ${responseStatus}`)
  let since = 0, seen = -1
  while (performance.now() - began < LONGEST) {
    await frame()
    if (!still()) since = 0
    else if (!since || seen !== eye.changed) { since = performance.now(); seen = eye.changed }
    else if (!eye.asked && performance.now() - Math.max(since, eye.answered) > QUIET) {
      if (document.body.matches('.noted')) throw new Error(`the page tells of a trouble: ${document.querySelector('#notes')?.innerText}`)
      return since
    }
  }
  throw new Error(`never at rest: ${JSON.stringify({ asked: eye.asked, fonts: document.fonts.status, opening: document.body?.className })}`)
}
eye.press = async css => {
  const place = all(css).find(one => one.checkVisibility())
  if (!place) throw new Error(`nothing to press: ${css}`)
  await frame()
  const began = performance.now()
  place.click()
  return await eye.wait() - began
}

/** Milliseconds this browser takes right now for a page of our own making: words cut and sorted, a thousand boxes laid out. */
eye.work = () => {
  const took = Array.from({ length: 7 }, () => {
    const began = performance.now(), place = document.createElement('div')
    const words = Array.from({ length: 6000 }, (_, at) => String(Math.sin(at) * 1e6)).sort().map(word => word.replace(/\d{3}/g, '$&,'))
    place.innerHTML = words.slice(0, 1000).map(word => `<p style="display:inline-block;padding:2px"><b>${word}</b> ${word}</p>`).join('')
    document.body.append(place)
    const high = place.offsetHeight
    place.remove()
    return performance.now() - began + high * 0
  }).sort((one, other) => one - other)
  return took[1]
}
})()
