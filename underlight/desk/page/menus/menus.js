import { fill, h, remember, remembered } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, model, show } from '../state.js'
import { icon } from '../icons.js'
import * as base from './base.js'
import * as style from './style.js'
import * as settings from './settings.js'
import { learn } from './server_side.js'
import { keepModel } from './last.js'
import { came } from '../feed/feed.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('menus.css', import.meta.url).href }))

const MENUS = { base: base.menu, style: style.menu, settings: settings.menu }
const NEIGHBOUR = 120, GAP = 6, EDGE = 12
const HOLDS = '.menu-glass, .opens, .knob-list, dialog, .tip-note, .drawers'
/** The line is drawn anew when a menu goes. Its keys are pressed first, or the press would be lost. */
const KEYS = '.key, .lays'
let open = '', soon = 0
/** Whoever turns a lot has the settings lie at the right edge for good. The other two menus come in their place and go again. */
const PINNED = 'underlight-pinned', roomy = matchMedia('(min-width: 900px)')
let pinned = remembered(PINNED) === 'yes'
const lies = () => pinned && roomy.matches
function pin() {
  pinned = !pinned
  remember(PINNED, pinned ? 'yes' : 'no')
  open = pinned ? '' : 'settings'
  show()
  foot.querySelector('.pins')?.focus()
}
export const isOpen = () => open

const head = h('div', { class: 'menu-head' }), body = h('div', { class: 'menu-body' }), foot = h('div', { class: 'menu-foot' })
/** One glass for all three: only what lies in it changes, so it does not blink when the pointer goes on to the neighbour. */
export const glass = h('div', { class: 'menu-glass knob-panel', role: 'group', hidden: true }, head, body, foot)

export function openMenu(name) {
  clearTimeout(soon)
  if (open === name) return
  open = name
  if (name) { MENUS[name].opens(); body.scrollTop = 0 }
  show()
}
const close = () => openMenu('')

/** A word on the slip with what it stands for now; `called` is what the words themselves do not say. */
export const opener = (name, words, small = [], called = '') => h('button', { type: 'button', class: 'opens', 'data-menu': name, title: called, 'aria-label': [called, words].filter(Boolean).join(' '), 'aria-expanded': String(open === name),
  onclick: event => { openMenu(open === name ? '' : name); if (open && !event.detail) (body.querySelector('[aria-pressed=true]') ?? body.querySelector('button'))?.focus() },
  onpointerenter: event => { if (event.pointerType === 'mouse' && open && open !== name) soon = setTimeout(() => openMenu(name), NEIGHBOUR) }, onpointerleave: () => clearTimeout(soon) },
name === 'settings' && icon('tune'), h('span', {}, words), ...small.slice(0, 3).map(one => h('small', {}, one)), small.length > 0 && h('i', { class: 'was-set' }), icon('more'))
export const openers = () => [opener('base', base.name()), opener('style', style.name(), style.more()), opener('settings', settings.name(), settings.changed(), say('feed.settings'))]
export const openersKey = () => [open, base.name(), style.name(), style.more(), settings.name(), settings.changed()]

addEventListener('pointerdown', event => { if (open && !event.target.closest?.(`${HOLDS}, ${KEYS}`)) close() }, true)
addEventListener('click', event => { if (open && event.target.closest?.(KEYS)) close() })
addEventListener('keydown', event => {
  if (!open || event.defaultPrevented || document.querySelector('.knob-list, dialog[open]')) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopImmediatePropagation()
    const was = open
    close()
    return document.querySelector(`.opens[data-menu=${was}]`)?.focus()
  }
  const by = { ArrowDown: 1, ArrowUp: -1 }[event.key], rows = [...body.querySelectorAll('.menu-take')]
  if (!by || !rows.length || !document.activeElement?.closest('.menu-glass')) return
  event.preventDefault()
  const now = rows.findIndex(row => row.parentElement.contains(document.activeElement))
  rows[Math.min(rows.length - 1, Math.max(0, now + by))].focus()
}, true)
addEventListener('resize', () => { laidFor = ''; if (open || pinned) show() })

const phone = matchMedia('(max-width: 700px)')
let laidFor = ''
/** Under its word or over it, on the side with more room, and never past the edge of the window. There it stays until it is closed, whatever becomes of the word. */
function lay(menu) {
  const word = open && document.querySelector(`.opens[data-menu=${open}]`)
  const now = `${open} ${lies()}`
  if (now === laidFor) return
  laidFor = now
  if (lies()) {
    const top = document.getElementById('bar').getBoundingClientRect().bottom + 4
    return void (glass.style.cssText = `top:${top}px;max-height:${document.getElementById('bags').getBoundingClientRect().top - 8 - top}px`)
  }
  if (!word || phone.matches) return void (glass.style.cssText = '')
  // the glass lies beside the slip and not in it: a surrounding that is a layer of its own would keep the pictures from it
  const form = glass.offsetParent.getBoundingClientRect(), slip = glass.previousElementSibling.getBoundingClientRect(), its = word.getBoundingClientRect(), wide = Math.min(menu.wide, document.documentElement.clientWidth - 2 * EDGE)
  const below = document.documentElement.clientHeight - slip.bottom, above = slip.top, up = above > below
  const left = Math.max(EDGE, Math.min(its.left - EDGE, document.documentElement.clientWidth - EDGE - wide)) - form.left
  glass.style.cssText = `width:${wide}px;left:${left}px;max-height:${(up ? above : below) - GAP - EDGE}px;${up ? `--from:8px;bottom:${form.bottom - slip.top + GAP}px` : `top:${slip.bottom - form.top + GAP}px`}`
}

let family = ''
/** Called once with every drawing of the page, after the line on the slip. */
export function showMenus(there) {
  if (!there) open = ''
  document.body.classList.toggle('settings-lie', Boolean(there && lies()))
  if (!desk.opened || !desk.card) return
  learn()
  if (there) keepModel(came(desk.card.id))
  if (family !== model()) { family = model(); style.leaveOthers() }
  else if (there) style.leaveOthers()
  const shown = open || (there && lies() ? 'settings' : ''), menu = MENUS[shown], at = body.scrollTop
  glass.hidden = !shown
  if (!shown) return void (laidFor = '')
  glass.classList.toggle('lies-there', lies())
  if (glass.dataset.menu !== shown && !open) menu.opens()
  glass.dataset.menu = shown
  const search = menu.head?.() ?? null
  if (head.firstElementChild !== search) head.replaceChildren(...search ? [search] : [])
  if (!menu.busy?.() && fill(body, [shown, ...menu.key()], () => menu.make(close))) body.scrollTop = at
  menu.after?.(body)
  fill(foot, [spoken(), shown, menu.footKey?.(), lies(), roomy.matches], () => [...menu.foot(close), shown === 'settings' && roomy.matches && h('button', { type: 'button', class: 'menu-sign pins', 'aria-pressed': String(pinned), title: say(pinned ? 'menus.unpin' : 'menus.pin'), 'aria-label': say('menus.pin'), onclick: pin }, icon('pin'))])
  lay(menu)
}
