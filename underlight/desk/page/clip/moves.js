import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, filmOf, nameOf, pictureAt } from '../state.js'
import { act as ask, sendOrKeep } from '../actions.js'
import { act } from '../sign.js'
import { back, choices } from './choices.js'
import { address } from './film.js'
import { begun } from '../begun.js'

/** A picture that is to move. From a clip one begins with its picture once more, or with where it ended. */
export function movesOver(version, name, width, card, away) {
  const made = filmOf(version) && version.card === card.id ? version : null, start = made && desk.sheet.versions.find(({ id }) => id === made.source)
  // a clip from words has no first picture on the sheet, so one can only go on from its end
  const work = begun('movesOn', name + version.picture)
  let last = work.had?.own.last ?? Boolean(filmOf(version) && !made)
  const its = start ?? version, still = wide => pictureAt(nameOf(desk.sheet.id, its.id), its.picture, wide)
  const image = h('img', { alt: version.idea, src: still(width) })
  const end = filmOf(version) && h('video', { src: address(filmOf(version).file), muted: true, playsinline: true, preload: 'auto', 'aria-label': version.idea, onloadedmetadata: () => { end.currentTime = end.duration - .5 / (filmOf(version).facts.rate ?? 16) } })
  const view = h('div', { class: 'view plays-here' }), show = () => view.replaceChildren(last ? end : image)
  show()
  function ending() {
    const canvas = h('canvas', { width: end.videoWidth, height: end.videoHeight })
    canvas.getContext('2d').drawImage(end, 0, 0)
    return canvas.toDataURL('image/png')
  }
  const beside = redraw => end && h('div', { class: 'several may', role: 'group', 'aria-label': say('clip.from') }, h('span', { class: 'quiet' }, say('clip.from')), ...[made && [false, 'clip.from.start'], [true, 'clip.from.end']].filter(Boolean).map(([end, words]) =>
    h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(end === last), onclick: () => { last = end; show(); redraw() } }, say(words))))

  const { place } = choices(card, made, { work: { had: work.had, keep: ({ its }) => work.keep({ its, own: { last } }) }, hint: say('clip.hint'), beside, pictures: () => [last ? ending() : still()], async go(given) {
    if (last && !await ask('keep_frame', { sheet: desk.sheet.id, version: version.id, at: 'last' })) return null
    return sendOrKeep('draw', { ...given, sheet: desk.sheet.id }, true)
  } })
  return { beside: place, picture: h('div', { class: 'parts' }, h('div', { class: 'head' }, act('back', say('desk.never_mind'), { class: 'away', onclick: () => back(away) })), view) }
}
