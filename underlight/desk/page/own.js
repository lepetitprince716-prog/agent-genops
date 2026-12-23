import { h } from './dom.js'
import { say } from './server.js'
import { desk, drawnFromWords, filmOf, nameOf, onlyWords, pictureAt, top } from './state.js'
import { putOnTop } from './actions.js'
import { act } from './sign.js'

/** A picture that was brought in and has no words yet. */
export const isOwn = version => Boolean(version?.state === 'done' && !version.card && !version.settings.stage && !version.pieces?.some(piece => piece.kind === 'model') && !drawnFromWords(version))

/** Whether ComfyUI's editor has nodes to show: those that drew it, or the first card that goes on from a picture. */
export const hasNodes = version => !version || Boolean(version.card) || isOwn(version) && !filmOf(version) && desk.cards.some(({ takes, gives }) => takes?.picture === 'picture' && gives === 'picture')

/** The paper that was lifted out of a photo, and the photo: each leads to the other. A picture kept from a clip leads back to the clip. */
export function paperNote() {
  const version = top()
  if (!isOwn(version)) return null
  const photo = desk.sheet.versions.find(other => other.id === version.source), paper = desk.sheet.versions.find(other => !other.card && other.source === version.id)
  if (!photo && !paper) return null
  const other = photo ?? paper
  return h('div', { class: 'from' }, h('img', { src: pictureAt(nameOf(desk.sheet.id, other.id), other.picture, 320), alt: '' }),
    h('div', {}, h('p', {}, say(filmOf(photo) ? 'clip.kept' : photo ? 'desk.lifted' : 'desk.whole_photo')), act(filmOf(photo) ? 'play' : 'image', say(filmOf(photo) ? 'clip.keep.enough' : photo ? 'desk.use_whole' : 'desk.use_paper'), { onclick: () => putOnTop(other.id) })))
}

/** What it can become: three cards that show it. */
export const becomes = () => ['line', 'colour', 'change', 'use'].flatMap(id => desk.cards.filter(card => card.envelope === id && card.id !== desk.circle && !onlyWords(card) && card.pictures?.to)).slice(0, 3)
