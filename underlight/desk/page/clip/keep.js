import { h } from '../dom.js'
import { say } from '../server.js'
import { desk } from '../state.js'
import { act as ask } from '../actions.js'
import { act } from '../sign.js'
import { button } from '../finish/beside.js'
import { drawPens } from '../pens.js'
import { film } from './film.js'
import { begun } from '../begun.js'

const KINDS = ['mine', 'mp4', 'gif', 'webp']

/** Where the clip goes decides what it is saved as. */
export function keepOver(version, name, width, card, away) {
  const beside = h('div', { class: 'moves' })
  const work = begun('keepsOn', name)
  let kind = work.had ?? 'mine'

  async function save() {
    beside.replaceChildren(h('p', { class: 'line', role: 'status' }, say(kind === 'gif' || kind === 'webp' ? 'clip.keep.making' : 'clip.keep.writing')))
    const kept = await ask('save_as', { sheet: desk.sheet.id, version: version.id, place: kind })
    if (!kept) return draw()
    beside.replaceChildren(h('p', { class: 'line', role: 'status' }, say('saving.kept', { name: kept.file.split(/[\\/]/).at(-1) })),
      h('div', { class: 'foot' }, desk.offers.has('show_saved') && act('image', say('clip.keep.show'), { onclick: () => ask('show_saved', { file: kept.file }) }), button(say('clip.keep.enough'), away)))
  }

  function draw() {
    beside.replaceChildren(h('div', { class: 'kept-as', role: 'radiogroup', 'aria-label': say('clip.keep.as') }, ...KINDS.map(one => h('label', {}, h('span', { class: `opt ${work.had ? 'yours' : ''}`, 'data-pen': 'ring' }, h('input', { type: 'radio', name: 'kept-as', checked: one === kind, onchange: () => { kind = work.had = one; work.keep(one); draw() } }), h('span', {}, say(`clip.keep.${one}`))), h('span', { class: 'quiet' }, say(`clip.keep.${one}.for`))))),
      h('div', { class: 'foot' }, button(say('desk.save'), save)))
    queueMicrotask(() => drawPens())
  }
  draw()
  return { beside, picture: h('div', { class: 'parts' }, film(version, width)[0]) }
}
