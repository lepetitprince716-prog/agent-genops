import { h } from '../dom.js'
import { ask, offered, say, speak, spoken, told } from '../server.js'
import { tiles } from './tiles.js'
import { about } from './about.js'
import { putAway } from './lists.js'

const NAMES = ['style', 'base', 'picture', 'pack']
const PAGE = 60
let host = null
let again = null

/** What the open drawer shows is old, if it is this one. */
export const lookAgain = on => again?.(on)

/**
 * Open the drawers. `on`: which one first. `sheet`, `model`: what the person has in hand. `styles`: what it wears, as `{ name, strength }`.
 *
 * `language`: when the page around does not speak one yet.
 *
 * `packs(found, { act, close })`: lays out node packs; without it there is no drawer for them. `said`: a sentence to begin with.
 *
 * What the person decides comes back through the functions given: `wear(styles)`, `drawWith({ model, base, styles })`, `lay({ sheet, version })`.
 * For a node, `choose({ file, strength })` is given instead, and only the drawer `on` is shown, with `shelf` only what lies in that folder.
 */
export async function openDrawers(given) {
  host?.remove()
  const [offers] = await Promise.all([offered(), given.language && given.language !== spoken() ? speak(given.language) : spoken() || speak(document.documentElement.lang || navigator.language)])
  host = document.createElement('div')
  document.body.append(host)
  lettering()
  drawer(host, { styles: [], sheet: '', model: '', ...given }, offers)
}

/** The desk brings its lettering with it; ComfyUI's editor does not have it. */
function lettering() {
  if ([...document.fonts].some(font => font.family.replace(/["']/g, '') === 'Marker')) return
  const font = new FontFace('Marker', `url(${new URL('../fonts/marker.woff2', import.meta.url).href})`)
  document.fonts.add(font)
  font.load().catch(() => {})
}

function drawer(host, given, offers) {
  const from = document.activeElement
  const names = given.choose ? [given.on] : NAMES.filter(name => name !== 'pack' || (given.packs && offers.has('list_packs')))
  const state = { on: given.on ?? 'style', words: '', items: [], total: 0, unread: 0, hand: {}, one: null, styles: [...given.styles], tellAi: false }
  let asked = 0, timer = 0
  const mine = again = on => { if (on === state.on) load() }

  const teach = !given.choose && offers.has('open_training') ? () => { location.href = '/underlight/training/' } : null
  const nav = h('nav', {})
  const search = h('input', { type: 'search', autocomplete: 'off', spellcheck: false, oninput: () => { clearTimeout(timer); timer = setTimeout(() => { state.words = search.value.trim(); begin() }, 160) } })
  const place = h('main', { tabindex: '-1' })
  const foot = h('footer', { hidden: true, role: 'status' })
  const head = h('header', {}, h('div', { class: 'top' }, nav, h('button', { type: 'button', class: 'quiet', onclick: () => dialog.close() }, say('drawers.close'))), search)
  const dialog = h('dialog', { 'aria-label': say(`drawers.${state.on}`), onclose: end, onclick: event => { if (event.target === dialog) dialog.close() } }, head, place, foot)
  const root = host.attachShadow({ mode: 'open' })
  root.append(h('link', { rel: 'stylesheet', href: new URL('./drawers.css', import.meta.url).href }), dialog)
  dialog.lang = spoken()
  // Keys pressed in here are not meant for the page or for ComfyUI's canvas below.
  for (const kind of ['keydown', 'keyup', 'keypress', 'paste', 'copy']) host.addEventListener(kind, event => event.stopPropagation())

  function end() {
    clearTimeout(timer)
    asked = -1
    if (again === mine) again = null
    host.remove()
    from?.focus?.()
  }

  const inHand = () => ({ sheet: given.sheet, model: given.model, shelf: given.shelf, worn: state.styles.map(style => style.name) })

  function begin() {
    state.one = null
    state.items = []
    foot.hidden = true
    nav.replaceChildren(...names.map(name => h('button', { type: 'button', 'aria-current': name === state.on ? 'page' : null, onclick: () => { state.on = name; search.value = state.words = ''; begin(); search.focus() } }, say(`drawers.${name}`))))
    search.placeholder = say(`drawers.find.${state.on}`)
    search.setAttribute('aria-label', search.placeholder)
    search.hidden = false
    place.scrollTop = 0
    load()
  }

  /** While files are still being read, the first page is asked for again until all are there. */
  async function load(after = 0) {
    const turn = ++asked
    const answer = state.on === 'pack' ? await ask('list_packs', { find: state.words }) : await ask('open_drawer', { what: state.on, words: state.words, after, ...(state.on === 'picture' ? {} : inHand()) })
    if (turn !== asked) return
    if (!answer.ok) return void place.replaceChildren(wrong(answer.trouble))
    if (state.on === 'pack') return void place.replaceChildren(given.packs(answer.result, { act, close: () => dialog.close() }))
    const { items, total, unread, hand, tell_ai } = answer.result
    const kept = after ? [...state.items.slice(0, after), ...items] : items
    const changed = JSON.stringify([kept, unread]) !== JSON.stringify([state.items, state.unread])
    Object.assign(state, { items: kept, total, unread, hand, tellAi: tell_ai })
    if (changed || !after) tiles(place, state, { pick, more: () => load(state.items.length), node: !!given.choose, allow, away, teach })
    if (unread) follow()
  }

  function follow() {
    timer = setTimeout(() => {
      if (state.one) return
      if (state.items.length <= PAGE && place.scrollTop < 80) load()
      else follow()
    }, 400)
  }

  let left = 0
  async function pick(item) {
    clearTimeout(timer)
    left = place.scrollTop
    state.one = item
    asked++
    const answer = await ask('about_thing', { id: item.id })
    if (state.one !== item) return
    if (!answer.ok) return note(answer.trouble)
    search.hidden = true
    foot.hidden = true
    about(place, { ...item, ...answer.result, face: item.face }, { back, act, given, state, wear, choose, drawWith, note: (text, repair) => note(null, text, repair) })
    place.scrollTop = 0
    place.focus({ preventScroll: true })
  }

  function back() {
    const id = state.one?.id
    state.one = null
    search.hidden = false
    tiles(place, state, { pick, more: () => load(state.items.length), node: !!given.choose, allow, away, teach })
    place.scrollTop = left
    place.querySelector(`[data-id="${id}"]`)?.focus({ preventScroll: true })
    if (state.unread) load()
  }

  function wear(item, strength) {
    state.styles = state.styles.filter(style => style.name !== item.file)
    if (strength !== null) state.styles.push({ name: item.file, strength })
    given.wear?.(state.styles)
  }

  function drawWith(chosen) {
    dialog.close()
    given.drawWith(chosen)
  }

  function choose(chosen) {
    dialog.close()
    given.choose(chosen)
  }

  async function act(name, asking, then) {
    const answer = await ask(name, asking)
    if (!answer.ok) return void note(answer.trouble)
    if (then) return then(answer.result)
    if (name === 'show_in_folder') return
    if (answer.result.sheet) {
      dialog.close()
      return given.lay?.(answer.result)
    }
    if (answer.result.away) {
      begin()
      return note(null, say('drawers.away.done', { name: answer.result.name }), { do: 'use_thing', with: { id: answer.result.away, do: 'bring_back' }, say: say('drawers.bring_back') })
    }
    if (answer.result.back) {
      begin()
      return note(null, say('drawers.back.done', { name: answer.result.back }))
    }
    begin()
    if (answer.result.say || answer.next) note(null, answer.result.say || answer.next.say)
  }

  async function away() {
    const answer = await ask('list_put_away')
    if (!answer.ok) return note(answer.trouble)
    clearTimeout(timer)
    asked++
    search.hidden = foot.hidden = true
    putAway(place, answer.result, { act, back: begin })
  }

  const allow = yes => { state.tellAi = yes; ask('let_ai_read_pictures', { yes }) }

  const wrong = trouble => h('p', { role: 'alert' }, told(trouble).say)

  function note(trouble, text = '', repair = null) {
    const repairs = trouble ? told(trouble).repairs.filter(known => offers.has(known.do)) : repair ? [repair] : []
    foot.replaceChildren(h('span', {}, trouble ? told(trouble).say : text), ...repairs.map(known => h('button', { type: 'button', onclick: () => act(known.do, known.with) }, known.say)))
    foot.hidden = false
  }

  dialog.showModal()
  begin()
  if (given.said) note(null, given.said)
  search.focus()
}
