import { h } from '../dom.js'
import { say } from '../server.js'
import { act } from '../sign.js'
import { desk, nameOf, pictureAt, show, top } from '../state.js'
import { toFeed } from '../feed/opening.js'
import { lay, lies, openedIn, picturesOf } from '../brothers.js'
import { redraw } from '../actions.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('batch.css', import.meta.url).href }))

const STEP = 160, SWIPE = 48, WIDEST = 1400

const fileOf = (version, number) => picturesOf(version)[number - 1]?.file || version.picture
const addressOf = (version, number, width) => `${pictureAt(nameOf(desk.sheet.id, version.id), fileOf(version, number), width)}${picturesOf(version).length > 1 ? `&number=${number}` : ''}`
const sharp = wide => Math.min(2560, Math.ceil(wide * devicePixelRatio / STEP) * STEP)

function open(number) {
  lay(number)
  Object.assign(desk, { open: '' })
  show()
  setTimeout(() => document.querySelector('.one .whole')?.focus({ preventScroll: true, focusVisible: false }))
}

/** One picture large, with what it was made with in the margin below it. */
export function one(version, number) {
  const lying = picturesOf(version), piece = lying[number - 1], chosen = desk.cards.find(({ id }) => id === version.card)?.models.find(({ id }) => id === version.choice), seed = piece?.facts.seed ?? version.settings.seed
  const wide = sharp(Math.min(document.getElementById('table').clientWidth, WIDEST))
  const away = Boolean(piece?.away)
  let from = null
  const swipes = {
    onpointerdown: event => { from = event.pointerType === 'mouse' ? null : event.clientX },
    onpointerup: event => { const by = from === null ? 0 : event.clientX - from; from = null; if (Math.abs(by) > SWIPE) step(by < 0 ? 1 : -1) }
  }
  return h('section', { class: 'sheet picture contact one', style: `--ratio:${version.width ? version.width / version.height : 1}` }, h('div', { class: 'paper' }),
    h('div', { class: 'head' }, act('back', say('batch.back.one'), { onclick: toFeed }), !away && h('div', { class: 'acts' },
      h('a', { class: 'act', href: addressOf(version, number), target: '_blank' }, h('span', {}, say('batch.full'))),
      act('save', say('batch.save'), { href: addressOf(version, number), download: fileOf(version, number).split('/').at(-1) }))),
    h('div', { class: 'mat' }, h('figure', { class: 'cells' },
      h('div', { class: 'view whole', tabindex: '0', role: 'group', 'aria-label': say('batch.which', { number }), ...swipes }, away ? h('div', { class: 'told-so' }, h('p', {}, say('desk.picture_gone')), h('button', { type: 'button', class: 'key', onclick: redraw }, say('desk.redraw')))
        : h('img', { src: addressOf(version, number, wide), alt: piece?.facts.prompt || version.idea, draggable: 'false' })),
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
  h('button', { type: 'button', disabled: !lies(piece), 'aria-label': say('batch.which', { number: place + 1 }), 'aria-current': place + 1 === number ? 'true' : null, onclick: () => open(place + 1) }, lies(piece) ? h('img', { src: addressOf(version, place + 1, STEP), alt: '' }) : h('i'), h('span', {}, String(place + 1)))))
