import { h } from '../dom.js'
import { say } from '../server.js'
import { act } from '../sign.js'
import { desk, nameOf, show, top } from '../state.js'
import { toFeed } from '../feed/opening.js'
import { lay, lies, openedIn, picturesOf, seenAs } from '../brothers.js'
import { addressAt, ahead, largest } from './large.js'
import { redraw } from '../actions.js'
import { closer } from '../drawers/closer.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('batch.css', import.meta.url).href }))

const SMALL = 160, SWIPE = 48

const fileOf = (version, number) => picturesOf(version)[number - 1]?.file || version.picture
const here = version => nameOf(desk.sheet.id, version.id)
const addressOf = (version, number, width) => addressAt(here(version), fileOf(version, number), width, number, picturesOf(version).length)

function open(number) {
  lay(number)
  Object.assign(desk, { open: '' })
  show()
  setTimeout(() => document.querySelector('.one .whole')?.focus({ preventScroll: true, focusVisible: false }))
}

/** One picture large, with what it was made with in the margin below it. */
export function one(version, number) {
  const lying = picturesOf(version), piece = lying[number - 1], chosen = desk.cards.find(({ id }) => id === version.card)?.models.find(({ id }) => id === version.choice), seed = piece?.facts.seed ?? version.settings.seed
  const away = Boolean(piece?.away), before = seenAs(here(version), number)
  /** Whoever looks at one of four mostly looks at the next. */
  const next = () => { if (desk.sheet) for (const by of [1, -1]) if (lies(lying[number - 1 + by])) ahead(here(version), lying[number - 1 + by].file, number + by, lying.length) }
  let from = null, swiped = -Infinity
  const nearer = () => {
    const near = number => ({ number, src: addressOf(version, number), small: addressOf(version, number, largest()), alt: lying[number - 1]?.facts.prompt || version.idea, wide: lying[number - 1]?.width || version.width, high: lying[number - 1]?.height || version.height })
    let now = number
    const beside = by => { for (let next = now + by; next >= 1 && next <= lying.length; next += by) if (lies(lying[next - 1])) return near(now = next); return null }
    closer(near(number), { step: beside, closed: ({ number: last }) => { if (last !== number) open(last) } })
  }
  const swipes = {
    onpointerdown: event => { from = event.pointerType === 'mouse' ? null : event.clientX },
    onpointerup: event => { const by = from === null ? 0 : event.clientX - from; from = null; if (Math.abs(by) > SWIPE) { swiped = event.timeStamp; step(by < 0 ? 1 : -1) } },
    onclick: event => { if (event.target.tagName === 'IMG' && event.timeStamp - swiped > 400) nearer() }
  }
  return h('section', { class: 'sheet picture contact one', style: `--ratio:${version.width ? version.width / version.height : 1}` }, h('div', { class: 'paper' }),
    h('div', { class: 'head' }, act('back', say('batch.back.one'), { onclick: toFeed }), !away && h('div', { class: 'acts' },
      h('a', { class: 'act', href: addressOf(version, number), target: '_blank' }, h('span', {}, say('batch.full'))),
      act('save', say('batch.save'), { href: addressOf(version, number), download: fileOf(version, number).split('/').at(-1) }))),
    h('div', { class: 'mat' }, h('figure', { class: 'cells' },
      h('div', { class: 'view whole', tabindex: '0', role: 'group', 'aria-label': say('batch.which', { number }), ...swipes }, away ? h('div', { class: 'told-so' }, h('p', {}, say('desk.picture_gone')), h('button', { type: 'button', class: 'key', onclick: redraw }, say('desk.redraw')))
        : h('img', { src: addressOf(version, number, largest()), alt: piece?.facts.prompt || version.idea, draggable: 'false', fetchpriority: 'high', onload: next, style: before && `background: url("${before}") center / cover` })),
      h('figcaption', {}, lying.length > 1 && h('b', {}, say('batch.which', { number })), h('span', { class: 'facts' }, h('span', {}, `${version.width} × ${version.height}`), chosen?.called && h('span', {}, chosen.called), seed !== undefined && h('span', {}, say('batch.seed', { seed })))))),
    h('div', { class: 'under' }))
}

function step(by) {
  const lying = picturesOf(top())
  for (let next = (openedIn(top()) || 1) + by; next >= 1 && next <= lying.length; next += by) if (lies(lying[next - 1])) return open(next)
}

addEventListener('keydown', event => {
  if (!document.querySelector('.contact.one') || event.target.closest?.('input, textarea, select, dialog, [role=slider], [popover]') || event.altKey || event.ctrlKey || event.metaKey || document.querySelector('dialog[open]')) return
  const by = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
  if (!by && (event.key !== 'Escape' || desk.menu || desk.turning || desk.open)) return
  event.preventDefault()
  event.stopImmediatePropagation()
  by ? step(by) : toFeed()
}, true)

/** The pictures of the press this one belongs to, small, above the words. */
export const strip = (version, number) => h('div', { class: 'brothers', role: 'group', 'aria-label': say('batch.lie', { count: picturesOf(version).length }), style: `--ratio:${version.width / version.height};--count:${picturesOf(version).length}` }, ...picturesOf(version).map((piece, place) =>
  h('button', { type: 'button', disabled: !lies(piece), 'aria-label': say('batch.which', { number: place + 1 }), 'aria-current': place + 1 === number ? 'true' : null, onclick: () => open(place + 1) }, lies(piece) ? h('img', { src: addressOf(version, place + 1, SMALL), alt: '' }) : h('i'), h('span', {}, String(place + 1)))))
