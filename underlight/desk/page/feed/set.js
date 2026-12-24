import { desk } from '../state.js'
import { known, say } from '../server.js'
import { titleOf } from '../wearing.js'
import { RATIOS } from '../batch/ratios.js'

const NEAR = .04
/** `2:3` for a size that is nearly that, else its pixels. */
export function ratioOf(wide, high) {
  if (!wide || !high) return ''
  const near = RATIOS.find(([one, other]) => Math.abs(Math.log(wide / high * other / one)) < NEAR)
  return near ? near.join(':') : `${wide} × ${high}`
}

const SAID_ELSEWHERE = ['height', 'count', 'prompt', 'idea', 'mark', 'begins']
const nice = value => typeof value === 'number' ? String(Math.round(value * 100) / 100) : String(value)
const dial = (card, id) => { const key = [`cards.dial.${id}`, `cards.batch.${id}`, `card.${card}.knob.${id}`, `card.${card}.${id}`].find(known); return key ? say(key) : id }

/** What somebody set by hand, in few words, each with the names of the values it stands for. What is as usual stands nowhere. */
export function handWords(values, { card, model = '', choices = [] }) {
  const said = []
  for (const [name, value] of Object.entries(values)) {
    if (SAID_ELSEWHERE.includes(name) || value === '' || value === null) continue
    if (name === 'width') said.push({ names: ['width', 'height'], words: ratioOf(value, values.height) })
    else if (name === 'styles') { for (const style of value) said.push({ names: ['styles'], style: style.name, words: `${titleOf(style.name)}${style.strength === 1 ? '' : ` ${nice(style.strength)}`}` }) }
    else if (name === 'quality') { if (value !== 'standard') said.push({ names: ['quality'], words: say(`cards.batch.quality.${value}`) }) }
    else if (typeof value !== 'object') said.push({ names: [name], words: typeof value === 'boolean' ? dial(card, name) : `${dial(card, name)} ${nice(value)}` })
  }
  const its = model && choices.find(({ id }) => id === model)
  if (its) said.push({ names: ['model'], words: its.called ?? its.name })
  return said
}

export const onSlip = () => handWords(desk.touched, { card: desk.card.id, model: desk.model === desk.card.model ? '' : desk.model, choices: desk.card.models })
