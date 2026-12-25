import { ask, offered } from './server.js'

/** Asked while most of the page is still on its way, and good for one answer: whoever asks later, or for another sheet, asks anew. */
const sheet = location.hash.slice(1), language = new URLSearchParams(location.search).get('language') ?? ''
let first = { sheet, page: ask('open_page', { sheet, language }), offers: offered() }

export function openPage(given) {
  const its = first
  first = null
  return its?.sheet === given.sheet && given.language === language ? its : { page: ask('open_page', given), offers: null }
}
