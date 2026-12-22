export const $ = id => document.getElementById(id)

export function h(tag, given = {}, ...inside) {
  const element = document.createElement(tag)
  for (const [name, value] of Object.entries(given)) {
    if (value === undefined || value === null || value === false) continue
    if (name.startsWith('on')) element.addEventListener(name.slice(2), value)
    else if (name === 'style') element.style.cssText = value
    else if (name in element && typeof value !== 'string') element[name] = value
    else element.setAttribute(name, value === true ? '' : value)
  }
  element.append(...inside.flat().filter(part => part !== undefined && part !== null && part !== false && part !== ''))
  return element
}

const drawn = new WeakMap()

/** Fill a place again only when what it shows has changed, so that focus and scrolling stay where they are. */
export function fill(place, key, make) {
  const wanted = JSON.stringify(key)
  if (drawn.get(place) === wanted) return false
  drawn.set(place, wanted)
  const focused = place.contains(document.activeElement) ? sameAs(document.activeElement) : null
  place.replaceChildren(...[make()].flat(2).filter(Boolean))
  if (focused) [...place.querySelectorAll('button, input, a, select, textarea')].find(element => sameAs(element) === focused)?.focus({ preventScroll: true })
  return true
}

const sameAs = element => [element.tagName, element.id, element.name, element.value, element.textContent, element.getAttribute('aria-label')].join('|')

export function settle(change) {
  if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches || document.hidden) return change()
  // a quicker second change skips the first movement, which is no error
  document.startViewTransition(change).ready.catch(() => {})
}
