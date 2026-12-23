import { fill, h } from '../dom.js'
import { ask, say, sentences, size, spoken, told } from '../server.js'
import { act, kept, pictureAt, refresh, school, show } from './state.js'
import { main, paper, quiet, sheet } from './parts.js'
import * as recipe from './recipe.js'
import * as who from './who.js'

const GOING = ['starting', 'training', 'waiting']
const TOLD = ['hub.nearer', 'hub.again', 'training.putting_together']

export const edge = data => ({ fact: data.run ? say(`training.page.run.${data.run.state}`, { minutes: Math.max(1, Math.round(data.run.seconds_left / 60)) }) : '', pictures: (data.run?.samples ?? []).slice(0, 1).concat((data.run?.samples ?? []).slice(1).slice(-1)).map(sample => sampleAt(data, sample)) })

const sampleAt = (data, sample) => `/underlight/training/${data.id}/sample/${sample.step}`

export function draw(place, data) {
  const { run, before, busy, tried } = data, alone = who.free(data) && Boolean(school.open)
  const fetching = busy && ['training_trainer', 'download'].includes(busy.kind) ? busy : null
  fill(place, [spoken(), data.id, run?.state, run?.trouble, Boolean(run?.step), run?.why, run?.samples.length, run?.versions.length, before?.needs, before?.trouble, Boolean(before), tried?.state, fetching?.kind, school.busy, school.open, school.numbers, school.wrote, data.stage], () => {
    const going = GOING.includes(run?.state)
    return sheet('train', {
      foot: foot(data, going, fetching)
    },
    !alone && h('div', { class: `learning ${run?.afresh ? 'told-more' : ''}` }, ...pictures(data, going)),
    h('div', { class: 'ruler', hidden: alone && !fetching && tried?.state !== 'running' }, h('div', { class: 'grown' }), run && h('div', { class: `marks ${run.total / run.save_every > 6 ? 'many' : ''}` }, ...marks(run))),
    h('div', { class: 'who-trains' }),
    h('div', { class: 'ways' }),
    h('p', { class: `${before && !run ? '' : 'large '}tells`, role: 'status' }),
    h('div', { class: 'more-of-it' },
      run && quiet(say('training.page.numbers'), () => { school.numbers = !school.numbers; show() }), wrong(data)?.details && quiet(say('training.page.wrote'), () => { school.wrote = !school.wrote; show() }), quiet(say(school.open === 'recipe' ? 'training.page.recipe.close' : run ? 'training.page.recipe.look' : 'training.page.recipe'), () => recipe.open(data))),
    school.numbers && run && h('p', { class: 'numbers' }),
    school.wrote && wrong(data)?.details && h('pre', { class: 'wrote' }, wrong(data).details),
    h('div', { class: 'recipe' }))
  })
  who.line(place.querySelector('.who-trains'), data)
  who.strips(place.querySelector('.ways'), data)
  recipe.draw(place.querySelector('.recipe'), data)
  if (tried?.state === 'ended' && school.collected !== data.mark) { school.collected = data.mark; ask('train_try', { training: data.id }).then(refresh) }
  const share = run ? run.step / run.total : tried?.state === 'running' ? tried.step / tried.total : fetching ? fetching.done / fetching.total : 0
  place.querySelector('.ruler').style.setProperty('--share', share)
  place.querySelector('.ruler').classList.toggle('fetching', Boolean(fetching))
  const sentence = place.querySelector('.tells'), words = saying(data, fetching)
  if (sentence.textContent !== words) sentence.textContent = words
  const numbers = place.querySelector('.numbers')
  if (numbers) numbers.textContent = say(data.rehearsal ? 'training.page.numbers.rehearsal' : 'training.page.numbers.line', { step: run.step, total: run.total, seconds: run.seconds_per_step.toFixed(2), loss: run.loss.toFixed(4), side: run.resolution, card: run.card })
}

/** What ended the learning, or the try before it. */
const wrong = ({ run, tried }) => { const trouble = run ? run.state === 'failed' && run.trouble : tried?.trouble; return trouble ? told(trouble) : null }

function saying(data, fetching) {
  const { run, before, tried, stage } = data
  if (fetching) return sentences(TOLD.includes(fetching.said?.text) && say(fetching.said.text, fetching.said), say('training.page.fetching', { done: size(fetching.done), total: size(fetching.total) }))
  if (school.busy === 'stop_trying') return say('training.page.saving.try')
  if (school.busy === 'train_run' && run && GOING.includes(run.state)) return say('training.page.saving')
  if (wrong(data)) return wrong(data).say
  if (run) return run.say
  if (before?.trouble) return told(before.trouble).say
  if (tried) return tried.say ?? say('training.page.trying.starts')
  if (before?.needs.length) return say('training.page.needs', { size: gigabytes(before.needs.reduce((sum, need) => sum + need.bytes, 0)) })
  return before?.say ?? (stage === 'describe' ? say('training.page.words_first') : '')
}

const gigabytes = bytes => new Intl.NumberFormat(spoken(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(bytes / 1e9)

/** Left what it looks like without the style, right what it draws now, from the same words. Before the first one: the person's pictures. */
function pictures(data, going) {
  const [first, ...later] = data.run?.samples ?? []
  const newest = later.at(-1)
  const own = h('figure', {}, h('div', { class: 'four' }, ...kept(data).slice(0, 9).map(picture => h('img', { src: pictureAt(data, picture, 256), alt: '' }))), h('figcaption', {}, say('training.page.your_pictures', { count: data.kept })))
  const left = first ? h('figure', {}, h('img', { src: sampleAt(data, first), alt: '' }), h('figcaption', {}, say('training.page.first'))) : own
  const waits = paper(h('p', {}, say(first || !data.run || !going ? 'training.page.will_appear' : 'training.page.no_samples')))
  const right = newest ? h('figure', {}, h('img', { src: sampleAt(data, newest), alt: '' }), h('figcaption', {}, say('training.page.newest', { step: newest.step }))) : h('figure', {}, waits)
  return [left, h('span', { class: 'arrow' }), right]
}

function marks(run) {
  const whole = Math.round(run.total / run.save_every)
  return Array.from({ length: whole }, (_, n) => h('span', { class: run.versions.some(version => version.step === (n + 1) * run.save_every) ? 'saved' : '' }, h('span', { class: 'long' }, say('training.page.version', { number: n + 1 })), h('span', { class: 'short' }, String(n + 1))))
}

function foot(data, going, fetching) {
  const { run, before, id } = data
  if (fetching) return [h('p'), quiet(say('training.page.stop_fetching'), () => act('stop', { id: fetching.task }))]
  if (going) return [h('p', {}, say('training.page.leave')), main(say('training.page.pause'), () => act('train_run', { training: id, do: 'pause' }), school.busy === 'train_run')]
  if (run?.state === 'done') return [h('p'), main(say('training.page.see'), () => { school.here = 'compare'; show() })]
  const repairs = wrong(data)?.repairs ?? [], [first] = repairs, helps = first && first.do !== 'train_run'
  const others = repairs.slice(helps ? 1 : 0).filter(repair => repair.do !== 'train_run' && !(repair.do === 'train_ways' && who.free(data))).map(repair => quiet(repair.say, () => school.mend(repair)))
  // Going on is only offered where it can end otherwise than the last time.
  const begin = () => { school.open = ''; act('train_run', { training: id }) }
  const again = !helps || repairs.some(repair => ['train_run', 'train_try'].includes(repair.do))
  const on = repairs.find(repair => repair.do === 'train_run')?.say ?? say(run?.step || run?.state === 'failed' ? 'training.page.go_on' : 'training.page.from_start')
  if (run) return [
    h('p'),
    ...others,
    run.versions.length > 0 && quiet(say('training.page.enough'), async () => { if (await act('train_run', { training: id, do: 'finish' })) { school.here = 'compare'; show() } }),
    again && (helps ? quiet : main)(on, () => act('train_run', { training: id }), school.busy === 'train_run'),
    helps && !(first.do === 'train_ways' && school.open === 'who') && main(first.say, () => school.mend(first), Boolean(school.busy))
  ]
  if (before?.needs.length) return [h('p', {}, say('training.page.needs.why')), main(say('training.page.fetch', { size: gigabytes(before.needs.reduce((sum, need) => sum + need.bytes, 0)) }), () => fetchAll(before.needs), Boolean(school.busy))]
  if (before?.trouble) return [h('p'), ...told(before.trouble).repairs.map(repair => main(repair.say, () => school.mend(repair)))]
  if (['running', 'ended'].includes(data.tried?.state)) return [h('p', {}, say('training.page.try.why')), main(say('training.page.stop_fetching'), () => act('stop_trying', { training: id }), Boolean(school.busy) || data.tried.state === 'ended')]
  if (helps) return [h('p'), ...others, !repairs.some(repair => repair.do === 'train_try') && quiet(say('training.page.try'), () => act('train_try', { training: id })), again && quiet(say('training.page.train'), begin), main(first.say, () => school.mend(first), Boolean(school.busy))]
  return [h('p', {}, say('training.page.stop_any_time')), before && quiet(say('training.page.try'), () => act('train_try', { training: id, again: data.tried?.state === 'done' })), main(say('training.page.train'), begin, Boolean(school.busy) || !before)]
}

/** One click for all that is missing: when the first has arrived, the next begins, and then the learning. */
async function fetchAll(needs) {
  const { id } = school.data
  for (const need of needs) {
    if (!await act(need.do, need.with)) return
    while (school.data.busy) await new Promise(done => setTimeout(done, 1000))
    if (school.data.id !== id || school.data.before?.needs.some(other => other.do === need.do && other.with.name === need.with.name)) return
  }
  await act('train_run', { training: id })
}
