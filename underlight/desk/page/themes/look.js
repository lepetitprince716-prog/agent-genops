import { settle } from '../dom.js'
import { ask } from '../server.js'

/**
 * How the page looks: which skin and which theme, by day or by night, the person's own colours, the picture behind it. The server makes one style sheet of it, `/underlight/theme.css`,
 * which the page waits for before it shows anything. What is chosen or pulled at here takes its place at once, and goes to the server when the hand is off.
 */
let look = null, kept = '', going = false, next = null, told = () => {}

export const chosen = () => look
export const heedLook = act => { told = act }

/** What the server says is chosen. A browser that was put into daylight before looks could be kept stays in it. */
export function given(theirs) {
  look = theirs.chosen || !document.documentElement.classList.contains('lit') ? theirs : { ...theirs, when: 'day' }
  told()
}

/** Somebody chose something, on this page, on another one or in a chat. */
export async function heard(settings) {
  const now = JSON.stringify(settings.desk?.look ?? null)
  if (!look || now === kept || now === 'null') return
  kept = now
  const answer = await ask('choose')
  if (!answer.ok || kept !== now) return
  given(answer.result.look)
  await wear(null)
}

/** `still`: the finger is down, and only the newest colour counts. */
export function pull(change, still = true) {
  look = { ...look, ...change }
  return wear(look, still)
}

/** Shows `change` at once and has it kept. What the server refuses is taken back, and its sentence comes as the answer. */
export async function choose(change, sent = change) {
  const before = look
  // the first choice also keeps the daylight this browser was in
  const first = !look.chosen && look.when !== 'night' && !sent.when ? { when: look.when } : {}
  pull(change, false)
  told()
  return keptAs(await ask('choose', { ...first, ...sent }), before)
}

export async function layFile(file) {
  const answer = await fetch(`/underlight/wallpaper?name=${encodeURIComponent(file.name)}&language=${document.documentElement.lang}`, { method: 'POST', headers: { 'X-Underlight': '1' }, body: file })
  return keptAs(await answer.json(), look)
}

async function keptAs(answer, before) {
  if (answer.ok) given(answer.result.look ?? answer.result)
  else look = before
  await wear(answer.ok ? null : look.chosen ? null : look)
  told()
  return answer.ok ? '' : answer.trouble.say
}

/** One at a time and always the newest. `null` is what is kept. */
function wear(wanted, still = false) {
  next = { wanted, still }
  return going || (going = lay().finally(() => { going = false }))
}

async function lay() {
  while (next) {
    const { wanted, still } = next
    next = null
    const css = await colours(wanted)
    if (css === null || next && !still) continue
    const own = document.getElementById('theme')
    if (own.tagName === 'STYLE' && own.textContent === css) continue
    const put = () => { own.replaceWith(Object.assign(document.createElement('style'), { id: 'theme', textContent: css })); told(); dispatchEvent(new Event('themed')) }
    still ? put() : settle(put)
  }
}

export const colours = (wanted, more = '') => fetch(`/underlight/theme.css?${wanted ? `try=${encodeURIComponent(JSON.stringify(bare(wanted)))}` : ''}${more}`).then(answer => answer.ok ? answer.text() : null).catch(() => null)

const bare = ({ skin, theme, when, own, wallpaper, dim, blur }) => ({ skin, theme, when, own, wallpaper, dim, blur })
