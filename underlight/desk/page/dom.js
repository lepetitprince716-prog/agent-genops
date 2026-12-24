export const $ = id => document.getElementById(id)

/** What this browser keeps for the page from one visit to the next. One that keeps nothing, or has no room left, forgets it. */
export const remembered = name => { try { return localStorage.getItem(name) } catch { return null } }
export const remember = (name, value) => { try { localStorage.setItem(name, value) } catch { /* the page goes on without */ } }

let put = (element, text) => element.append(text)
/** The page lays its texts with places for breaking, in the face of their language. Whoever takes this file alone goes without. */
export const putWordsWith = how => { put = how }

export function h(tag, given = {}, ...inside) {
  const element = document.createElement(tag)
  for (const [name, value] of Object.entries(given)) {
    if (value === undefined || value === null || value === false) continue
    if (name.startsWith('on')) element.addEventListener(name.slice(2), value)
    else if (name === 'style') element.style.cssText = value
    else if (name in element && typeof value !== 'string') element[name] = value
    else element.setAttribute(name, value === true ? '' : value)
  }
  for (const part of inside.flat()) {
    if (part === undefined || part === null || part === false || part === '') continue
    typeof part === 'string' ? put(element, part) : element.append(part)
  }
  return element
}

const drawn = new WeakMap()

/** Fill a place again only when what it shows has changed, so that focus and scrolling stay where they are. */
export function fill(place, key, make) {
  const wanted = JSON.stringify(key)
  if (drawn.get(place) === wanted) return false
  const before = document.activeElement
  if (place.contains(before) && before.type === 'number' && before.value !== before.defaultValue) {
    // somebody is typing a number here
    before.addEventListener('blur', () => setTimeout(() => fill(place, key, make)), { once: true })
    return false
  }
  drawn.set(place, wanted)
  const focused = place.contains(before) ? sameAs(before) : null
  place.replaceChildren(...[make()].flat(2).filter(Boolean))
  const after = focused && [...place.querySelectorAll('button, input, a, select, textarea')].find(element => sameAs(element) === focused)
  if (after) {
    after.focus({ preventScroll: true })
    if (after.type === 'number') after.select()
  }
  return true
}

const sameAs = element => element.id || [element.tagName, element.id, element.name, element.value, element.textContent, element.getAttribute('aria-label')].join('|')

/** The change comes a frame later where it moves. Who goes on with what it brings waits for it. */
export function settle(change) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches || document.hidden) return change()
  const { ready, updateCallbackDone } = document.startViewTransition(change)
  // a quicker second change skips the first movement, which is no error
  ready.catch(() => {})
  return updateCallbackDone
}
