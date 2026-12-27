import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { act, drawnAt, refresh, school, show, start } from './state.js'
import { choice, main, quiet, sheet, slip } from './parts.js'
import { comparison } from './compare.js'

export const edge = data => ({ fact: data.in_drawer ? say('training.page.kept') : '' })

export function draw(place, data) {
  if (school.strengths && !data.strengths?.verdict) return void comparison(place, data, 'strengths')
  if (school.strengths) { school.strengths = false; school.row = null }
  const { in_drawer: there, comparison: compared } = data
  const version = school.version ?? there?.version ?? compared?.verdict?.version ?? compared?.columns.at(-1)?.version
  fill(place, [spoken(), data.id, there, version, school.cover, school.changing, school.busy, data.strengths?.verdict, data.stage], () => there && !school.changing ? kept(data, there) : keep(data, compared, version))
  const rehearsed = place.querySelector('.rehearsed')
  if (rehearsed) rehearsed.textContent = say('training.rehearsal.kept', { name: data.name })
}

const coverOf = (data, version, row) => {
  const rows = data.comparison?.rows ?? []
  const chosen = rows.find(other => other.id === row) ?? rows.find(other => other.answer?.includes(version)) ?? rows[0]
  return chosen && { row: chosen.id, file: chosen.cells[version] }
}

function keep(data, compared, version) {
  const cover = coverOf(data, version, school.cover)
  const strength = data.strengths?.verdict && data.strengths.columns[0].version === version ? data.strengths.verdict.strength : 0
  return sheet('keep', {
    foot: data.rehearsal ? [h('p', { class: 'rehearsed' }), quiet(say('training.page.new'), () => start('', true))] : [h('p', {}, data.terms), main(say('training.page.keep'), async () => {
      const name = document.querySelector('#keep-name').value.trim()
      if (await act('train_keep', { training: data.id, version, name, cover: cover?.row ?? '', strength })) { school.changing = false; show() }
    }, Boolean(school.busy) || !version)]
  },
  h('div', { class: 'keeping' },
    h('div', {}, h('div', { class: 'cover' }, cover?.file && h('img', { src: drawnAt(data, cover.file, 1024), alt: '' })),
      h('div', { class: 'covers' }, ...(compared?.rows ?? []).filter(row => row.cells[version]).map(row => h('button', { type: 'button', 'aria-pressed': String(row.id === cover?.row), 'aria-label': say('training.page.cover', { idea: row.is }), onclick: () => { school.cover = row.id; hold(); show() } }, h('img', { src: drawnAt(data, row.cells[version], 256), alt: '' }))))),
    h('div', { class: 'about-it' },
      slip({ id: 'keep-name', 'aria-label': say('training.page.name'), maxlength: '60', oninput: hold, onblur: event => call(data, event.target.value) }, school.keepName ?? data.in_drawer?.name ?? data.name),
      h('fieldset', {}, h('legend', { class: 'unseen' }, say('training.page.which')), h('div', { class: 'in-a-row' }, ...(compared?.columns ?? []).filter(column => column.version).map(column => choice('version', say('training.page.version', { number: column.version.slice(1) }), '', column.version === version, () => { school.version = column.version; hold(); show() })))),
      h('div', {}, h('p', {}, say('training.page.strength', { strength: strength || data.in_drawer?.strength || 1 })), quiet(say('training.page.strengths'), () => { school.strengths = true; school.row = null; hold(); act('train_compare', { training: data.id, strength_of: version }) })))))
}

/** A name counts as soon as the field is left. Only the title of the page changes, so that a click on the way out is not lost. */
async function call(data, name) {
  if (!name.trim() || name.trim() === data.name) return
  const answer = await ask('train_call', { training: data.id, name })
  await refresh()
  if (!answer.ok) { school.trouble = answer.trouble; show() }
}

const hold = () => { school.keepName = document.querySelector('#keep-name')?.value }

function kept(data, there) {
  const cover = coverOf(data, there.version, there.cover)
  const wear = `/underlight/?${new URLSearchParams({ wear: there.wear, strength: there.strength, model: there.choice })}`
  return sheet('keep', { foot: [h('p', {}, data.terms), quiet(say('training.page.change'), () => { school.changing = true; show() }), there.choice && h('a', { class: 'button main', href: wear }, say('training.page.wear'))] },
    h('div', { class: 'keeping' }, h('div', { class: 'cover' }, cover?.file && h('img', { src: drawnAt(data, cover.file, 1024), alt: '' })),
      h('div', { class: 'about-it' }, h('p', { class: 'huge' }, say('training.kept', { name: there.name })), h('p', {}, data.base), h('p', {}, say('training.page.strength', { strength: there.strength })))))
}
