import { h, fill } from '../dom.js'
import { spoken } from '../server.js'
import { act } from '../sign.js'
import { sendOrKeep } from '../actions.js'
import { desk, isWall, top, view } from '../state.js'
import { canStepBack, draftAt, go, modeOf, startOver, stepBack, word } from './place.js'
import { forNextWall, hasWishes, rate, ratingOf } from './rating.js'
import { large } from './large.js'
import { marks } from './marks.js'
import { wishNote } from './note.js'

let shown = null

/** What stayed: the best one large with what one says of it, the others beside it, and the next sensible step. */
export function endOf(version) {
  const rating = ratingOf(version)
  shown = { id: version.id, number: rating.best || rating.kept.at(-1), title: h('h2'), large: h('div', { class: 'contents' }), beside: h('div', { class: 'beside-it' }) }
  shown.back = act('undo', word('four.back'), { onclick: () => stepBack(top()) })
  const sheet = h('section', { class: 'sheet spread ended' }, h('div', { class: 'paper' }), h('div', { class: 'head' }, shown.title, h('div', { class: 'acts' }, shown.back, act('pictures', word('whole'), { onclick: () => go(version, '') }))), h('div', { class: 'stayed' }, shown.large, shown.beside))
  shown.sheet = sheet
  sheet.style.setProperty('--shape', version.width ? version.width / version.height : 2 / 3)
  tell(version)
  return [sheet]
}

export const nextWall = version => sendOrKeep('draw', forNextWall(version, { idea: version.idea, card: version.card, model: version.choice, sheet: desk.sheet.id, settings: {} }))
export const nextWallSays = version => word(ratingOf(version).kept.length > 1 ? 'more' : 'more.one')

function tell(version) {
  const rating = ratingOf(version)
  if (!rating.kept.includes(shown.number)) shown.number = rating.best || rating.kept.at(-1)
  const { number } = shown, wished = hasWishes(version), others = rating.kept.length > 1
  shown.back.disabled = !canStepBack(version)
  shown.title.textContent = number === rating.best ? word('kept.best') : word('kept', { count: rating.kept.length })
  if (fill(shown.large, [number], () => h('div', { class: 'whole-one', style: `background-image:url("${draftAt(version, number, 160)}")`, role: 'img', 'aria-label': `${word('number', { number })}. ${version.pieces[number - 1].facts.prompt ?? ''}` }, h('img', { src: draftAt(version, number, 640), alt: '', draggable: 'false' })))) shown.marks = marks(version, number, shown.large.firstElementChild)
  shown.marks.draw()
  fill(shown.beside, [spoken(), number, rating.kept, rating.best, wished], () => {
    const draws = [{ says: word('large'), go: () => { if (number !== rating.best) rate(version, { best: number }); return large(version, number) } }, { says: nextWallSays(version), go: () => nextWall(version) }]
    if (wished) draws.reverse()
    return [shown.marks.five, shown.marks.wrote,
      others && h('div', { class: 'kept-ones', role: 'group', 'aria-label': word('kept', { count: rating.kept.length }) }, ...[...rating.kept].sort((one, other) => one - other).map(one => h('button', { type: 'button', 'aria-label': word('number', { number: one }), 'aria-pressed': String(one === number), onclick: () => { shown.number = one; tell(top()) } }, h('img', { src: draftAt(version, one, 160), alt: '' })))),
      wished && wishNote(),
      h('div', { class: 'choices' }, ...draws.map(({ says, go }, place) => h('button', { type: 'button', class: place ? 'key low' : 'key', onclick: go }, says)), h('button', { type: 'button', class: 'key low', onclick: () => startOver(version) }, word('anew')))]
  })
}

view(() => { if (shown?.sheet.isConnected && isWall(top()) && top().id === shown.id && modeOf(top()) === 'end') tell(top()) })
