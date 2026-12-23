import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, filmOf, nameOf, pictureAt } from '../state.js'
import { act as ask, sendOrKeep } from '../actions.js'
import { act } from '../sign.js'
import { choices } from './choices.js'

/** A picture that is to move. From a clip one begins with its picture once more, or with where it ended. */
export function movesOver(version, name, width, card, away) {
  const made = filmOf(version) && version.card === card.id ? version : null, start = made && desk.sheet.versions.find(({ id }) => id === made.source)
  let last = false
  const image = h('img', { alt: version.idea }), show = () => {
    const its = start && !last ? start : version
    image.src = pictureAt(nameOf(desk.sheet.id, its.id), its.picture, width)
  }
  show()
  const more = redraw => made ? [h('div', { class: 'several may', role: 'group', 'aria-label': say('clip.from') }, h('span', { class: 'quiet' }, say('clip.from')), ...[[false, 'clip.from.start'], [true, 'clip.from.end']].map(([end, words]) =>
    h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(end === last), onclick: () => { last = end; show(); redraw() } }, say(words))))] : []

  const { place } = choices(card, made, { hint: say('clip.hint'), more, async go(given) {
    if (last && !await ask('keep_frame', { sheet: desk.sheet.id, version: version.id, at: 'last' })) return
    await sendOrKeep('draw', { ...given, sheet: desk.sheet.id, settings: given.settings }, true)
  } })
  return { beside: place, picture: h('div', { class: 'parts' }, h('div', { class: 'head' }, act('back', say('desk.never_mind'), { class: 'away', onclick: away })), h('div', { class: 'view' }, image)) }
}
