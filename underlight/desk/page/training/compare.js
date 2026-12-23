import { fill, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { act, again, drawnAt, kept, pictureAt, school, show, upwards } from './state.js'
import { grow, main, quiet, ring, sheet } from './parts.js'

export function edge(data) {
  const rows = data.comparison?.rows ?? []
  const best = data.comparison?.verdict?.version
  return { fact: data.comparison?.verdict ? say(`training.page.outcome.${data.comparison.verdict.outcome}`) : rows.some(row => row.answer) ? say('training.page.rows', { done: rows.filter(row => row.answer).length, all: rows.length }) : '', pictures: best ? rows.map(row => row.cells[best]).filter(Boolean).map(file => drawnAt(data, file, 160)) : [] }
}

const whole = row => Object.values(row.cells).every(Boolean)

export const draw = (place, data) => comparison(place, data, 'comparison')

/** One row at a time: the same words and the same seed, and one question. `which` is `comparison` or `strengths`. */
export function comparison(place, data, which) {
  const sheet_ = data[which], drawing = data.busy?.kind === 'training_compare'
  if (!sheet_ && data.run?.state === 'done' && !school.busy && !data.trouble && !school.trouble) act('train_compare', { training: data.id })
  if (sheet_ && (school.row === null || !sheet_.rows[school.row])) school.row = Math.max(0, sheet_.rows.findIndex(row => !row.answer))
  const row = sheet_?.rows[school.row]
  const judged = sheet_?.verdict && !school.lookingAgain
  if (school.answerFor !== `${data.id} ${which} ${row?.id}`) { school.answerFor = `${data.id} ${which} ${row?.id}`; school.answer = [...row?.answer ?? []] }
  const finished = Boolean(sheet_) && sheet_.drawn === sheet_.whole
  fill(place, [spoken(), data.id, which, row?.cells, sheet_?.rows.map(other => Boolean(other.answer)), judged && [sheet_.verdict, sheet_.notes], finished, school.row, school.answer, drawing, sheet_?.rows.every(other => other.answer) && school.busy, school.lookingAgain], () => judged && which === 'comparison' ? verdict(data, sheet_) : question(data, sheet_, row, which, drawing))
  if (!sheet_ || finished) return
  grow(place, sheet_.drawn / sheet_.whole)
  const left = place.querySelector('.left')
  if (left && drawing) left.textContent = say('training.page.compare.drawing', { left: sheet_.whole - sheet_.drawn })
}

function question(data, all, row, which, drawing) {
  if (!row) return sheet('compare', { share: 0, foot: [h('p', {}, say('training.page.compare.soon'))] }, h('div', { class: 'six' }, own(data), ...Array.from({ length: 5 }, () => h('div', { class: 'cell waits' }))))
  const next = all.rows.findIndex((other, n) => n > school.row && !other.answer)
  const open = next < 0 ? all.rows.findIndex((other, n) => n !== school.row && !other.answer) : next
  const ready = whole(row)
  return sheet('compare', {
    wide: true, share: all.drawn < all.whole ? all.drawn / all.whole : null,
    beside: [h('div', { class: 'rows' }, ...all.rows.map((other, n) => h('button', { type: 'button', class: `row-of ${other.answer ? 'answered' : ''}`, 'aria-current': n === school.row ? 'true' : null, onclick: () => { school.row = n; show() } }, other.is)))],
    foot: [
      h('p', { class: 'left' }, all.drawn < all.whole && !drawing ? say('training.page.compare.stopped') : ''),
      !ready && !drawing ? main(say('training.page.compare.go_on'), () => act('train_compare', { training: data.id, ...which === 'strengths' && { strength_of: all.columns[0].version } }))
        : main(say(`training.page.compare.${['none', 'one'][school.answer.length] ?? 'these'}`, { count: school.answer.length }), () => answer(data, all, row, which, open), !ready || open < 0 && Boolean(school.busy))
    ]
  },
  h('p', { class: 'large question' }, say(`training.page.compare.question.${data.aim}`)),
  h('div', { class: `six ${which}` }, own(data), ...all.columns.map(column => cell(data, row, column))))
}

/** The next row comes at once, so that nobody presses twice on a slow computer. */
async function answer(data, all, row, which, open) {
  const picked = school.answer, here = school.row
  row.answer = picked
  if (open >= 0) { school.row = open; upwards() }
  const told = await act('train_compare', { training: data.id, looks_like: { [row.id]: picked }, ...which === 'strengths' && { strength_of: all.columns[0].version } })
  if (told) school.lookingAgain = false
  else { row.answer = null; school.row = here }
  show()
}

const own = data => h('figure', { class: 'cell own' }, h('div', { class: 'four' }, ...kept(data).slice(0, 4).map(picture => h('img', { src: pictureAt(data, picture, 512), alt: '', decoding: 'sync' }))), h('figcaption', {}, say('training.page.yours_beside')))

function cell(data, row, column) {
  const file = row.cells[column.id], picked = school.answer.includes(column.id)
  const picture = file ? h('img', { src: drawnAt(data, file, 768), alt: '', decoding: 'sync' }) : h('span', { class: 'blank' })
  const label = h('span', { class: 'word' }, column.is, picked && ring())
  const larger = file && h('button', { type: 'button', class: 'larger', 'aria-label': say('training.page.larger'), onclick: () => enlarge(data, row, column) })
  if (!column.version) return h('figure', { class: 'cell without' }, h('div', { class: 'view' }, picture), larger, h('figcaption', {}, say('training.sheet.without')))
  return h('figure', { class: `cell ${picked ? 'picked' : ''} ${file ? '' : 'waits'}` },
    h('button', { type: 'button', class: 'view', 'aria-pressed': String(picked), disabled: !file, onclick: () => { school.answer = picked ? school.answer.filter(id => id !== column.id) : [...school.answer, column.id]; show() } }, picture, h('span', { class: 'under' }, label)), larger)
}

/** At full size, one after the other in the same place. Held down, the one without the style takes its place. */
function enlarge(data, row, first) {
  const all = data[school.strengths ? 'strengths' : 'comparison'].columns.filter(column => row.cells[column.id])
  let column = first
  const at = one => drawnAt(data, row.cells[one] ?? row.cells[column.id], 1536)
  const image = h('img', { alt: '' })
  const name = h('span')
  const plain = say('training.page.hold')
  const back = () => { image.src = at(column.id) }
  const hold = h('button', { type: 'button', onpointerdown: () => { image.src = at('without') }, onpointerup: back, onpointerleave: back }, plain)
  const like = h('button', { type: 'button', onclick: () => { school.answer = school.answer.includes(column.id) ? school.answer.filter(id => id !== column.id) : [...school.answer, column.id]; show(); turn(0) } })
  const turn = by => {
    column = all[(all.findIndex(other => other.id === column.id) + by + all.length) % all.length]
    back()
    name.textContent = column.is
    hold.hidden = like.hidden = !column.version
    like.textContent = say(school.answer.includes(column.id) ? 'training.page.not_like' : 'training.page.like')
  }
  const dialog = h('dialog', { class: 'large-picture', onclose: () => dialog.remove(), onclick: event => { if (event.target === dialog) dialog.close() }, onkeydown: event => { const by = { ArrowLeft: -1, ArrowRight: 1 }[event.key]; if (by) { event.preventDefault(); turn(by) } } }, image,
    h('footer', {}, h('button', { type: 'button', 'aria-label': say('training.page.before_it'), onclick: () => turn(-1) }, '‹'), name, h('button', { type: 'button', 'aria-label': say('training.page.after_it'), onclick: () => turn(1) }, '›'), like, hold, h('button', { type: 'button', onclick: () => dialog.close() }, say('desk.close'))))
  turn(0)
  document.body.append(dialog)
  dialog.showModal()
}

function verdict(data, all) {
  const { outcome, say: said, advice, version, votes } = all.verdict
  const best = version ?? Object.keys(votes).reduce((one, other) => votes[other] > votes[one] ? other : one)
  return sheet('compare', {
    beside: [quiet(say('training.page.compare.again'), () => { school.lookingAgain = true; school.row = 0; show() })],
    foot: outcome === 'not_learnt'
      ? [h('p'), quiet(say('training.page.keep_anyway'), () => { school.version = best; school.here = 'keep'; show() }), main(say('training.page.try_again'), again, Boolean(school.busy))]
      : [h('p'), quiet(say('training.page.try_again'), again), main(say('training.page.to_keep'), () => { school.version = best; school.here = 'keep'; show() })]
  },
  h('div', { class: `verdict ${outcome}` }, h('p', { class: 'huge' }, said), advice && h('p', { class: 'large' }, advice), ...all.notes.map(note => h('p', { class: 'warn' }, note))),
  h('div', { class: 'proof' }, ...all.rows.map(row => h('figure', { class: row.answer.includes(best) ? 'yes' : 'no' }, h('img', { src: drawnAt(data, row.cells[best], 384), alt: '' }), h('figcaption', {}, say(row.answer.includes(best) ? 'training.page.fits' : 'training.page.fits_not', { idea: row.is }))))))
}
