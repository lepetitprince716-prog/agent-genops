import { h } from '../dom.js'
import { say } from '../server.js'
import { icon } from '../icons.js'

const RESTS = 400, LEAVES = 220
/** The same poster four times, as the dial makes it at this value. */
const SEEN = { variety: ['0', '100'] }
const strip = (key, value) => SEEN[key]?.includes(value) && h('img', { class: 'seen', src: new URL(`seen/${key}-${value}.webp`, import.meta.url).href, alt: '', width: 400, height: 145 })
let open = null, leaving = 0

const stays = () => clearTimeout(leaving)
function leaves(sign) {
  stays()
  leaving = setTimeout(() => open?.sign === sign && close(), LEAVES)
}

function close() {
  stays()
  open?.place.remove()
  open?.sign.setAttribute('aria-expanded', 'false')
  open = null
}

function lay(sign, key) {
  close()
  const lines = say(`batch.tip.${key}`).split('\n'), place = h('div', { class: 'tip-note', popover: 'manual', role: 'tooltip', id: `tip-${key}`, onpointerenter: stays, onpointerleave: event => { if (event.pointerType === 'mouse') leaves(sign) } }, h('b', {}, lines[0]), ...lines.slice(1).map(line => {
    const [value, words] = line.split('\t')
    return words ? h('p', { class: 'at' }, h('span', {}, value), h('span', {}, words), strip(key, value)) : h('p', {}, line)
  }))
  const row = sign.closest('.deal')
  row.append(place)
  open = { sign, place }
  place.showPopover()
  sign.setAttribute('aria-expanded', 'true')
  // under its row or over it, so that what it speaks of stays free
  const at = row.getBoundingClientRect(), high = place.offsetHeight, wide = place.offsetWidth, under = at.bottom + 4 + high < innerHeight
  place.style.left = `${Math.max(8, Math.min(at.left - 12, innerWidth - wide - 8))}px`
  place.style.top = `${under ? at.bottom + 4 : Math.max(8, at.top - 4 - high)}px`
}

/** A question mark for a word people may take for something else. It says nothing one has to know before pressing. */
export function tip(key, name) {
  let soon = 0, byTouch = false
  const sign = h('button', { type: 'button', class: 'tip-sign', 'aria-label': say('batch.tip', { name }), 'aria-expanded': 'false', 'aria-describedby': `tip-${key}`,
    onpointerdown: event => { byTouch = event.pointerType !== 'mouse' },
    onpointerenter: event => { if (event.pointerType !== 'mouse') return; stays(); clearTimeout(soon); soon = setTimeout(() => sign.isConnected && open?.sign !== sign && lay(sign, key), RESTS) },
    onpointerleave: event => { if (event.pointerType === 'mouse') { clearTimeout(soon); leaves(sign) } },
    onclick: () => { clearTimeout(soon); open?.sign === sign ? close() : lay(sign, key) },
    onfocus: () => { if (!byTouch && sign.matches(':focus-visible')) lay(sign, key) }, onblur: () => { byTouch = false; if (open?.sign === sign) close() }
  }, icon('why'))
  return sign
}

addEventListener('pointerdown', event => { if (open && !open.place.contains(event.target) && !open.sign.contains(event.target)) close() }, true)
addEventListener('keydown', event => { if (event.key === 'Escape' && open) { event.preventDefault(); event.stopImmediatePropagation(); close() } }, true)
addEventListener('scroll', event => { if (open && !open.place.contains(event.target)) close() }, true)
