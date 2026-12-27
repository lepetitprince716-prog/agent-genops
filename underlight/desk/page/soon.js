import { ask, offered } from './server.js'

/** The head of the page has sent the first questions before any script was there. Each answer is good for once. */
export function sentAhead(name) {
  const its = globalThis.sent?.[name]
  if (its) delete globalThis.sent[name]
  return its
}

/** Asked while most of the page is still on its way, and good for one answer: whoever asks later, or for another sheet, asks anew. */
const sheet = location.hash.slice(1), language = new URLSearchParams(location.search).get('language') ?? ''
let first = { sheet, page: ask('open_page', { sheet, language }, sentAhead('open_page')), offers: offered() }

export function openPage(given) {
  const its = first
  first = null
  return its?.sheet === given.sheet && given.language === language ? its : { page: ask('open_page', given), offers: null }
}
