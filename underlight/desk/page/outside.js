import { h } from './dom.js'
import { desk, show, top } from './state.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('outside.css', import.meta.url).href }))

/** Cards of add-ons get their picture from outside and bring along what the page needs for that. What such a module offers stands in README.md. */
const here = {}

/** The module of the card whose sheet lies on the table, once it has arrived. */
export function outside() {
  const version = top(), page = (version ? desk.cards.find(card => card.id === version.card) : desk.card)?.page
  if (!page) return null
  if (!(page in here)) {
    here[page] = null
    import(page).then(module => { here[page] = module; show() }, () => { delete here[page] })
  }
  return here[page]
}

/** Everything is laid out and the next step is the person's. */
export const isYours = version => version?.state === 'yours'

/** A file that such a sheet waits for does not begin a sheet of its own. */
desk.outside = { bring: async file => Boolean(await outside()?.bring?.(file)) }
