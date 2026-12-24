import { h } from './dom.js'
import { say } from './server.js'
import { desk, show } from './state.js'
import { act as send } from './actions.js'
import { act } from './sign.js'

/** ComfyUI names the file by itself when it is only linked, so it is fetched first. */
export async function give(card, model = '') {
  const made = await send('give_card', { card: card.id, model })
  if (!made) return
  const file = made.file.split(/[\\/]/).pop(), address = URL.createObjectURL(await (await fetch(made.show)).blob())
  h('a', { href: address, download: file }).click()
  setTimeout(() => URL.revokeObjectURL(address), 60000)
  desk.given = { card: card.id, file }
  show()
  return true
}

export const canGive = card => Boolean(desk.offers.has('give_card') && card?.models.length && !card.own)

/** A card that came with the pack as a workflow for any ComfyUI. One of the person's own has its own line for it, and a card that opens a tool draws with no nodes. */
export function giveAct(card, model = () => '') {
  if (!canGive(card)) return null
  const there = () => h('span', { class: 'quiet given', role: 'status' }, say('desk.give.done'))
  const gives = act('inside', say('desk.give'), { class: 'given', onclick: async () => { if (await give(card, model())) gives.replaceWith(there()) } })
  return desk.given?.card === card.id ? there() : gives
}
