/** What lay on a sheet stays on top until all of the next one can be seen: between two pictures the paper is never empty. */
export function staysOver(old, next) {
  const awaited = [...next.querySelectorAll('img, video')].filter(one => !one.hidden && !canBeSeen(one))
  if (!awaited.length) return
  old.querySelector('.told-so')?.remove()
  old.classList.add('before')
  old.inert = true
  next.append(old)
  Promise.all(awaited.map(comes)).then(() => old.remove())
}

const isFilm = one => one.tagName === 'VIDEO'
const canBeSeen = one => isFilm(one) ? one.readyState > 1 : one.complete

/** An address that changes in the meantime is waited for as well, and one that leads nowhere ends the waiting. */
const comes = one => new Promise(done => { for (const kind of [isFilm(one) ? 'loadeddata' : 'load', 'error']) one.addEventListener(kind, done, { once: true }) }).then(() => one.decode?.().catch(() => {}))
