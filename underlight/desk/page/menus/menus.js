import { fill, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { desk, model, show } from '../state.js'
import { icon } from '../icons.js'
import * as base from './base.js'
import * as style from './style.js'
import * as settings from './settings.js'
import { learn } from './server_side.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('menus.css', import.meta.url).href }))

const MENUS = { base: base.menu, style: style.menu, settings: settings.menu }
const NEIGHBOUR = 120, GAP = 6, EDGE = 12
const HOLDS = '.menu-glass, .opens, .knob-list, dialog, .answer, .drawers'
let open = '', soon = 0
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

/** A word on the slip with what it stands for now. */
export const opener = (name, words, small = []) => h('button', { type: 'button', class: 'opens', 'data-menu': name, 'aria-expanded': String(open === name),
  onclick: event => { openMenu(open === name ? '' : name); if (open && !event.detail) (body.querySelector('[aria-pressed=true]') ?? body.querySelector('button'))?.focus() },
  onpointerenter: event => { if (event.pointerType === 'mouse' && open && open !== name) soon = setTimeout(() => openMenu(name), NEIGHBOUR) }, onpointerleave: () => clearTimeout(soon) },
h('span', {}, words), ...small.slice(0, 3).map(one => h('small', {}, one)), icon('more'))
export const openers = () => [opener('base', base.name()), opener('style', style.name()), opener('settings', say('feed.settings'), settings.changed())]
export const openersKey = () => [open, base.name(), style.name(), settings.changed()]

addEventListener('pointerdown', event => { if (open && !event.target.closest?.(HOLDS)) close() }, true)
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
addEventListener('resize', () => { if (open) show() })

const phone = matchMedia('(max-width: 700px)')
/** Under its word or over it, on the side with more room, and never past the edge of the window. */
function lay(menu) {
  const word = document.querySelector(`.opens[data-menu=${open}]`)
  if (!word || phone.matches) return void (glass.style.cssText = '')
  // the glass lies beside the slip and not in it: a surrounding that is a layer of its own would keep the pictures from it
  const form = glass.offsetParent.getBoundingClientRect(), slip = glass.previousElementSibling.getBoundingClientRect(), its = word.getBoundingClientRect(), wide = Math.min(menu.wide, document.documentElement.clientWidth - 2 * EDGE)
  const below = document.documentElement.clientHeight - slip.bottom, above = slip.top, up = above > below
  const left = Math.max(EDGE, Math.min(its.left - EDGE, document.documentElement.clientWidth - EDGE - wide)) - form.left
  glass.style.cssText = `width:${wide}px;left:${left}px;max-height:${(up ? above : below) - GAP - EDGE}px;${up ? `bottom:${form.bottom - slip.top + GAP}px` : `top:${slip.bottom - form.top + GAP}px`}`
}

let family = ''
/** Called once with every drawing of the page, after the line on the slip. */
export function showMenus(there) {
  if (!there) open = ''
  if (!desk.opened || !desk.card) return
  learn()
  if (family !== model()) { family = model(); style.leaveOthers() }
  else if (there) style.leaveOthers()
  glass.hidden = !open
  if (!open) return
  const menu = MENUS[open], at = body.scrollTop
  glass.dataset.menu = open
  const search = menu.head?.() ?? null
  if (head.firstElementChild !== search) head.replaceChildren(...search ? [search] : [])
  if (!menu.busy?.() && fill(body, [open, ...menu.key()], () => menu.make(close))) body.scrollTop = at
  menu.after?.(body)
  fill(foot, [spoken(), open, menu.footKey?.()], () => menu.foot(close))
  lay(menu)
}
