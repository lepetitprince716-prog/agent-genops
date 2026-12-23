import { h, fill } from '../dom.js'
import { spoken } from '../server.js'
import { act } from '../sign.js'
import { sendOrKeep } from '../actions.js'
import { desk, isWall, top, view } from '../state.js'
import { canStepBack, draftAt, go, isForSheet, leadsBack, modeOf, startOver, stepBack, word } from './place.js'
import { forNextWall, hasWishes, rate, ratingOf } from './rating.js'
import { large } from './large.js'
import { marks } from './marks.js'
import { wishNote } from './note.js'

let shown = null

/** What stayed: the best one large with what one says of it, the others beside it, and the next sensible step. */
export function endOf(version) {
  const rating = ratingOf(version)
  shown = { id: version.id, number: rating.best || rating.kept.at(-1), title: h('h2', { tabindex: '-1' }), large: h('div', { class: 'contents' }), beside: h('div', { class: 'beside-it' }) }
  shown.back = act('undo', word('four.back'), { onclick: () => stepBack(top()) })
  const sheet = h('section', { class: 'sheet spread ended' }, h('div', { class: 'paper' }), h('div', { class: 'head' }, shown.title, h('div', { class: 'acts' }, shown.back, act('pictures', word('whole'), { onclick: () => go(version, '') }))), h('div', { class: 'stayed' }, shown.large, shown.beside))
  shown.sheet = sheet
  sheet.style.setProperty('--shape', version.width ? version.width / version.height : 2 / 3)
  tell(version)
  return [sheet]
}

export const nextWall = version => sendOrKeep('draw', forNextWall(version, { idea: version.idea, card: version.card, model: version.choice, sheet: desk.sheet.id, settings: {} }))
export const nextWallSays = version => word(ratingOf(version).kept.length > 1 ? 'more' : 'more.one')

/** What stayed, and what somebody wrote on without keeping it. The best one and their own words come first, so that nobody looks for them. */
function lyingBeside({ best, kept, said }) {
  const noted = said.map(({ number }) => number), later = number => number === best ? 0 : noted.includes(number) ? 1 : 2
  return [...new Set([...kept, ...noted])].sort((one, other) => later(one) - later(other) || one - other)
}

function titleOf({ best, kept }, number) {
  if (number === best) return word('kept.best')
  return best || !kept.includes(number) ? word('number', { number }) : word('kept', { count: kept.length })
}

function tell(version) {
  const rating = ratingOf(version), lying = lyingBeside(rating)
  if (!lying.includes(shown.number)) shown.number = rating.best || rating.kept.at(-1)
  const { number } = shown, wished = hasWishes(version)
  shown.back.disabled = !canStepBack(version)
  shown.title.textContent = titleOf(rating, number)
  if (fill(shown.large, [number], () => h('div', { class: 'whole-one', style: `background-image:url("${draftAt(version, number, 160)}")`, role: 'img', 'aria-label': `${word('number', { number })}. ${version.pieces[number - 1].facts.prompt ?? ''}` }, h('img', { src: draftAt(version, number, 640), alt: '', draggable: 'false' })))) shown.marks = marks(version, number, shown.large.firstElementChild)
  shown.marks.draw()
  fill(shown.beside, [spoken(), number, rating.kept, lying, rating.best, wished], () => {
    const draws = [{ says: word('large'), go: () => { if (number !== rating.best) rate(version, { best: number }); return large(version, number) } }, { says: nextWallSays(version), go: () => nextWall(version) }]
    if (wished) draws.reverse()
    return [shown.marks.five, shown.marks.wrote,
      lying.length > 1 && h('div', { class: 'kept-ones', role: 'group', 'aria-label': word('kept', { count: rating.kept.length }) }, ...lying.map(one => {
        const its = [one === rating.best && 'best', !rating.kept.includes(one) && 'gone', rating.said.some(({ number }) => number === one) && 'written-on'].filter(Boolean)
        return h('button', { type: 'button', class: its.join(' '), 'aria-label': one === rating.best ? word('kept.best') : word('number', { number: one }), 'aria-pressed': String(one === number), onclick: () => { shown.number = one; tell(top()) } }, h('img', { src: draftAt(version, one, 160), alt: '' }))
      })),
      wished && wishNote(),
      h('div', { class: 'choices' }, ...draws.map(({ says, go }, place) => h('button', { type: 'button', class: place ? 'key low' : 'key', onclick: go }, says))),
      h('button', { type: 'button', class: 'key low anew', onclick: () => startOver(version) }, word('anew'))]
  })
}

addEventListener('keydown', event => {
  if (!isForSheet(event, shown?.sheet)) return
  const slip = event.target.closest('input')
  if (slip && event.key === 'Escape') slip.blur()
  else if (slip || !leadsBack(event)) return
  event.preventDefault()
  event.stopPropagation()
}, true)

view(() => { if (shown?.sheet.isConnected && isWall(top()) && top().id === shown.id && modeOf(top()) === 'end') tell(top()) })
