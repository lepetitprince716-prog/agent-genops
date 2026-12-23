import { ask, hear, say } from './hub.js'
import { heed, layOut } from './live.js'
import { follow, moment } from './moment.js'
import { own } from './own.js'
import { h, ring } from './signs.js'
import { said } from './said.js'
import { current, facts } from './sheet.js'
import { standing } from './table.js'
import { shield } from './words.js'

const lines = h('div'), choice = h('div', { className: 'ul-at-once', role: 'radiogroup' })
const usual = h('button', { type: 'button', className: 'ul-usual', onclick: () => layOut() })
/** Who turned a value and what for, and whether letting go of one is enough to draw. */
const place = h('div', { className: 'ul-hand ul-why' }, lines, h('div', { className: 'ul-row' }, usual, choice))
shield(place)

const plain = value => typeof value === 'number' ? Number(value.toFixed(3)) : value

function show(values) {
  if (!said()) return
  const turned = Object.entries(values).filter(([name, its]) => its.turned && its.by && its.by !== 'person' && !['prompt', 'idea', 'styles', 'base'].includes(name))
  lines.replaceChildren(...turned.map(([name, { by, was, value, why }]) => h('p', {}, h('b', {}, `${by}  ${say(`cards.dial.${name}`)} ${plain(was)} → ${plain(value)}`), why && h('span', {}, why))))
  usual.hidden = !facts()?.outside
  usual.textContent = say('cards.rulers.usual')
  place.classList.toggle('ul-empty', !turned.length && usual.hidden && choice.hidden)
}

let quick = false, atOnce = false, asked = ''
/** Only a computer that needs a moment for this picture offers it. */
async function measure() {
  const mark = current()
  if (!mark?.version || moment().phase === 'drawing') return
  const key = `${mark.sheet} ${mark.version} ${mark.choice}`
  if (key === asked) return
  asked = key
  const told = await ask('how_long', { card: mark.card, model: mark.choice, sheet: mark.sheet }).catch(() => ({}))
  quick = Boolean(told.quick)
  atOnce = Boolean(told.at_once)
  offer()
}

function offer() {
  choice.hidden = !quick
  choice.replaceChildren(...[[true, 'cards.at_once'], [false, 'cards.at_once.not']].map(([on, key]) => {
    const button = h('button', { type: 'button', role: 'radio', className: on === atOnce ? 'ul-opt ul-pick' : 'ul-opt', ariaChecked: on === atOnce, onclick: () => { atOnce = on; offer(); ask('draw_at_once', { on }) } }, h('span', {}, say(key)))
    if (on === atOnce) requestAnimationFrame(() => button.isConnected && button.prepend(ring(button.offsetWidth, button.offsetHeight, on ? 23 : 31)))
    return button
  }))
  place.classList.toggle('ul-empty', !lines.childElementCount && usual.hidden && choice.hidden)
}

heed(show)
follow(measure)
hear(told => {
  if (told.kind !== 'settings') return
  atOnce = Boolean(told.settings.cards?.at_once)
  offer()
})

standing((sheets, why) => {
  const now = said()
  if (why === 'left' || !now || !document.documentElement.dataset.underlight) return
  own(now.node, 'why', place)
  measure()
})
