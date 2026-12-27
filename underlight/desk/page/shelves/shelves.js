import { h } from '../dom.js'
import { ask, say, size } from '../server.js'
import { desk, model } from '../state.js'
import { valueOf } from '../dials.js'
import { openDrawer } from '../drawer.js'
import { does, face, from, together } from '../models.js'
import { drawers, drawWith, renamed } from '../wearing.js'
import { learn, love, loved } from '../menus/server_side.js'
import { face as pictureOf, heart } from '../drawers/tiles.js'
import { gallery } from './gallery.js'

/** What stands on the 模型 page, in the order of the envelopes. All that serves another picture than a new one is editing here. */
const PLACE = { draw: 'draw', video: 'move', '3d': 'solid' }, ORDER = ['draw', 'change', 'move', 'solid']
const placeOf = ({ jobs }) => PLACE[jobs[0]] ?? 'change'

const press = (words, given) => h('button', { type: 'button', ...given }, words)
const hearts = kind => ({ is: item => loved[kind].includes(item.loved ?? item.file), turn: item => { love(kind, item.loved ?? item.file); return loved[kind].includes(item.loved ?? item.file) }, words: item => say('menus.love', { name: item.name }) })

let told = null, answered = false
/** The models of our list, with what this computer makes of each. */
function learnModels(again) {
  if (!desk.offers.has('list_models')) return
  ask('list_models').then(({ ok, result }) => { if (ok) told = result; answered = true; again() }) // eslint-disable-line own/heard -- the files stand there without what our list says of them
}

const wayOf = id => desk.cards.find(({ id }) => id === 'text_to_picture')?.models.find(({ loads }) => loads === id)
const ours = () => told?.models.filter(({ id }) => desk.models.includes(id)) ?? []

function line(all, { act, close, pick, items, covers }) {
  const [first] = all, lacks = all.find(one => !one.ready), way = wayOf(first.id), file = items().find(({ belongs }) => belongs === first.id), isNow = way && way.id === model() && !valueOf('base')
  const least = all.toSorted((one, other) => (one.fit.least ?? Infinity) - (other.fit.least ?? Infinity))[0], item = { name: first.name, loved: way?.id ?? first.id }, picture = file?.face ? file : covers().includes(first.id) && { id: first.id, face: 'ours' }
  return h('li', { class: lacks ? 'absent' : '' },
    h('span', { class: 'sample' }, picture ? h('img', { src: pictureOf(picture, 240), alt: '', loading: 'lazy' }) : face(first)),
    h('div', {},
      file ? press(first.name, { class: 'name', onclick: () => pick(file) }) : h('span', { class: 'name' }, first.name),
      h('p', {}, does(all)),
      h('p', { class: 'soft' }, ...[!lacks && size(first.bytes), from(least.fit), say(`models.may.${first.licence}`)].filter(Boolean).map(part => h('span', {}, part)))),
    h('div', { class: 'can' },
      isNow ? h('span', { class: 'soft' }, say('shelves.now')) : lacks
        ? lacks.runs !== false && press(say('desk.first.fetch', { size: size(lacks.bytes_missing) }), { onclick: () => act('get_ready', { model: lacks.id }, close) })
        : way && press(say('drawers.draw_with'), { onclick: () => { close(); drawWith({ model: way.id, base: '' }) } }),
      heart(item, hearts('base'))))
}

function models(api) {
  const words = api.words().toLowerCase(), here = together(ours()).filter(all => !words || all.some(({ name }) => name.toLowerCase().includes(words)))
  if (!told) return null
  return h('div', { class: 'ours' },
    !words && h('p', { class: 'soft' }, told.computer),
    ...ORDER.flatMap(place => {
      const its = here.filter(([first]) => placeOf(first) === place).sort((one, other) => one.some(({ ready }) => !ready) - other.some(({ ready }) => !ready))
      return its.length ? [h('h3', {}, say(`desk.envelope.${place}`)), h('ul', {}, ...its.map(all => line(all, api)))] : []
    }),
    api.items().some(others) && h('h3', {}, say('shelves.yours')))
}
const others = ({ belongs }) => !ours().some(({ id }) => id === belongs)

/** The drawers of the desk, each a page of its own. */
export const pages = {
  base: () => ({
    title: say('desk.shelves.models'), find: say('shelves.find.base'), hearts: hearts('base'), begin: api => { learn(); learnModels(api.again) }, waits: () => !answered && desk.offers.has('list_models'), above: models, rest: others,
    tools: ({ close }) => [
      desk.offers.has('check_computer') && press(say('shelves.computer'), { class: 'quiet', onclick: () => { close(); openDrawer('computer') } }),
      desk.offers.has('list_packs') && press(say('shelves.packs'), { class: 'quiet', onclick: () => { close(); drawers('pack') } })
    ]
  }),
  style: () => ({
    title: say('desk.shelves.styles'), find: say('shelves.find.style'), hearts: hearts('style'), begin: api => learn().then(api.again), byBase: true, named: renamed,
    tools: ({ act, items }) => {
      const one = items().find(({ file }) => file.includes('.'))
      return [
        desk.offers.has('open_training') && h('a', { class: 'button', href: '/underlight/training/' }, say('shelves.train')),
        one && press(say('shelves.folder'), { class: 'quiet', onclick: () => act('show_in_folder', { id: one.id }, () => {}) })
      ]
    }
  }),
  picture: gallery
}
