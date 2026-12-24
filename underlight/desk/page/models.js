import { h } from './dom.js'
import { icon } from './icons.js'
import { known, say, size } from './server.js'
import { desk } from './state.js'

/** The models the cards of this desk draw with: a picture of what each does, then one line for that and one for the rest. */
export function models({ computer, models }, get) {
  const here = models.filter(model => desk.models.includes(model.id))
  const joined = together(here)
  const lines = joined.map(all => ({ all, face: face(all[0]) })).sort((one, other) => !one.face - !other.face)
  const tight = here.find(model => model.tight)
  return [h('p', { class: 'state' }, computer), tight && h('p', { class: 'state' }, say('models.fits.memory_tight', tight.fit)),
    h('ul', { class: 'models' }, ...lines.map(({ all, face }) => line(all, face, get)))]
}

/** Models that only come with another one stand in its line. */
export const together = here => here.filter(model => !here.some(other => other.id === model.with)).map(first => [first, ...here.filter(model => model.with === first.id)])

function line(all, face, get) {
  const [first] = all, lacks = all.find(model => !model.ready), can = lacks && lacks.runs !== false
  const least = all.toSorted((one, other) => (one.fit.least ?? Infinity) - (other.fit.least ?? Infinity))[0]
  const fetch = lacks && say('desk.first.fetch', { size: size(lacks.bytes_missing) })
  const rest = [from(least.fit), !can && (fetch || say('desk.model.here')), say(`models.may.${first.licence}`)].filter(Boolean)
  return h('li', {}, face,
    h('div', {}, h('h3', {}, first.name), h('p', {}, does(all)), h('p', { class: 'small' }, ...rest.map(part => h('span', {}, part))),
      ...all.filter(model => model.kept_damaged).map(model => h('p', { class: 'small' }, model.kept_damaged)),
      can && h('button', { type: 'button', onclick: () => get(lacks.id) }, fetch)))
}

export const does = all => all.length > 1 && known(`models.joined.${all[0].id}`) ? say(`models.joined.${all[0].id}`) : known(`models.short.${all[0].id}`) ? say(`models.short.${all[0].id}`) : all[0].what_for

const FROM = { card: 'less', smaller: 'tried', memory: 'memory', comfyui: 'comfyui', untried: 'untried' }
export const from = fit => say(`models.from.${FROM[fit.text.split('.').at(-1)] ?? 'card'}`, { ...fit, least: fit.text.endsWith('.card') ? fit.needed : fit.least ?? fit.needed })

/** What the first card that draws with it made; before that, the first card of the envelope that bears the name of its task. */
export function face({ id, jobs }) {
  const uses = desk.cards.filter(card => !card.opens && card.pictures?.to && card.models.some(one => one.loads === id))
  const card = uses.find(({ envelope }) => jobs.includes(envelope)) ?? uses[0]
  return card ? sample(card, one => one.loads === id) ?? h('i', { class: 'by-model', style: `background-image:url("${card.pictures.to}")` }, card.gives === 'clip' && h('i', { class: 'plays' }, icon('play'))) : null
}

/** One square of the strip with the same picture by each model of a card. A strip belongs to the options of the card's own choice, and to its models where it has none. */
export function sample(card, isIt) {
  const strip = !card.settings.some(({ kind, stands_for }) => kind === 'choice' && !stands_for) && card.pictures?.samples
  return strip ? h('i', { class: 'by-model', style: `--of:${card.models.length};--place:${card.models.findIndex(isIt)};background-image:url("${strip}")` }) : null
}
