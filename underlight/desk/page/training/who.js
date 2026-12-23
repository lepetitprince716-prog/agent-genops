import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { act, school, show } from './state.js'
import { quiet } from './parts.js'

const key = way => `${way.trainer} ${way.folder}`
const isTaken = (way, who) => Boolean(who) && key(way) === key(who)

/** Once something was learnt, the hands are taken. */
export const free = data => !data.run || data.run.afresh

/** Who trains and how long it takes, in one line. The others come only when somebody asks for them. */
export function line(place, data) {
  const { who } = data.before ?? {}
  place.hidden = !data.before || !free(data) && school.open !== 'who'
  fill(place, [spoken(), data.id, who, school.open], () => [
    who && h('p', { class: 'large' }, who.minutes ? say('training.page.who', who) : say('training.page.who.unmeasured', who)),
    quiet(say(school.open === 'who' ? 'desk.close' : who ? 'training.page.who.others' : 'training.page.who.see'), () => open(data))])
}

export function open(data) {
  Object.assign(school, { open: school.open === 'who' ? '' : 'who', found: null, own: false })
  show()
  if (school.open) return hearWays(data)
}

async function hearWays(data, look = '') {
  const answer = await ask('train_ways', { training: data.id, look })
  if (school.data.id !== data.id) return null
  if (answer.ok) school.ways = answer.result
  else if (!answer.closed) school.trouble = answer.trouble
  show()
  return answer.ok ? answer.result : null
}

const take = (data, way) => act('train_recipe', { training: data.id, trainer: way.trainer, folder: way.folder })

/** One strip of paper for each that could do it, and a last one for a trainer the person has. */
export function strips(place, data) {
  const ways = school.open === 'who' ? school.ways : null
  place.hidden = school.open !== 'who'
  fill(place, [spoken(), data.id, school.open, ways, data.before?.who, school.found, school.own, school.looking, school.unable, data.run?.state, data.tried?.state, school.busy === 'train_recipe'], () => {
    if (place.hidden) return []
    if (!ways) return [h('p', { class: 'soft', role: 'status' }, say('training.page.way.asking'))]
    return [
      ...inOrder(ways.ways, data.before?.who).map(way => strip(data, way)),
      own(data),
      ways.cannot.length > 0 && h('div', { class: 'unable' },
        quiet(say(school.unable ? 'training.page.way.cannot.close' : 'training.page.way.cannot', { count: ways.cannot.length }), () => { school.unable = !school.unable; show() }),
        school.unable && h('ul', {}, ...ways.cannot.map(one => h('li', {}, one.why))))
    ]
  })
}

/** What nobody chose lies first, unless it has just failed. What the person took stays where it was tapped. */
const inOrder = (ways, who) => who?.yours || ways.some(way => way.failed) ? ways : [...ways].sort((one, other) => isTaken(other, who) - isTaken(one, who))

function strip(data, way) {
  const taken = isTaken(way, data.before?.who), yours = taken && data.before.who.yours, failed = data.run?.state === 'failed' || data.tried?.state === 'failed', lacks = Object.entries(way.leaves_out)
  return h('div', { class: `way ${taken ? 'taken' : ''} ${yours ? 'yours' : ''}` },
    h('button', { type: 'button', 'aria-pressed': String(taken), disabled: school.busy === 'train_recipe', onclick: () => yours && !failed || take(data, way) },
      h('span', { class: 'word' }, way.name),
      h('span', {}, way.where),
      h('span', {}, way.minutes && !way.failed ? say('training.page.way.minutes', way) : way.tested_says),
      way.folder && h('span', { class: 'folder' }, way.folder)),
    taken && lacks.length > 0 && h('div', { class: 'lacks' }, h('p', {}, say('training.page.way.lacks')), h('ul', {}, ...lacks.map(([word, why]) => h('li', {}, h('code', {}, word), ' ', why)))))
}

function own(data) {
  if (!school.own) return h('div', { class: 'way' }, h('button', { type: 'button', onclick: () => { school.own = true; show(); queueMicrotask(() => document.querySelector('.way input')?.focus()) } }, h('span', { class: 'word' }, say('training.page.way.own'))))
  const field = h('input', { type: 'text', spellcheck: false, autocomplete: 'off', value: school.folder, placeholder: say('training.page.way.folder'), 'aria-label': say('training.page.way.folder'), oninput: event => { school.folder = event.target.value } })
  return h('form', { class: 'way mine', onsubmit: event => { event.preventDefault(); if (!school.looking) look(data) } },
    h('p', { class: 'word' }, say('training.page.way.own')),
    h('div', { class: 'asks' }, field, h('button', { type: 'submit', disabled: school.looking }, say(school.looking ? 'training.page.way.looking' : 'training.page.way.look'))),
    school.found && h('p', { role: 'status' }, school.found))
}

/** A folder somebody names is what they want to train with, so it is taken at once. What lies in the usual places is only shown. */
async function look(data) {
  const folder = school.folder.trim().replace(/^"|"$/g, ''), before = new Set((school.ways?.ways ?? []).map(key)), could = new Set((school.ways?.cannot ?? []).map(one => one.why))
  Object.assign(school, { looking: true, found: null })
  show()
  const told = await hearWays(data, folder || 'everywhere')
  school.looking = false
  if (told) {
    const come = told.ways.filter(way => way.folder && !before.has(key(way))), here = come[0] ?? told.ways.find(way => folder && way.folder === folder)
    school.found = come.length ? say('training.page.way.found', { names: come.map(way => way.name).join(', ') }) : here ? '' : told.cannot.find(one => !could.has(one.why))?.why ?? say('training.page.way.nothing')
    if (folder && here) await take(data, here)
  }
  show()
}
