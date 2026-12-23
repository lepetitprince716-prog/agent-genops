import { act as ask_, sendOrKeep } from '../actions.js'
import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { act } from '../sign.js'
import { desk, nameOf, pictureAt } from '../state.js'
import { setUp } from '../stage/mount.js'
import { turntable } from './turntable.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('turntable.css', import.meta.url).href }))

const SIZES = { wide: [1216, 832], tall: [832, 1216] }

export const solidOf = version => version?.state === 'done' ? version.pieces?.find(piece => piece.kind === 'model' && /\.glb$/i.test(piece.file)) : null

/** What stands in the place of the picture when a version is a solid thing: `head` its verbs, `view` the thing itself, `below` what one turns. */
export function solidOn(version) {
  const piece = solidOf(version), which = { sheet: desk.sheet.id, version: version.id }, name = nameOf(which.sheet, which.version)
  const table = turntable({ file: piece.file, cover: pictureAt(name, version.picture, 1280), about: say('solid.about', { name: desk.sheet.title }) })
  const below = h('div', { class: 'below' }), bones = desk.cards.find(card => Object.values(card.takes).includes('solid'))
  let given = null, pose = '', saved = null

  const from = async size => {
    const made = await ask_('draw_from_here', { ...which, camera: table.camera(size), lamp: table.lamp(), size, pose })
    if (made) await setUp(made.sheet, made.version)
  }
  const head = [
    act('save', say('desk.save'), { 'aria-expanded': 'false', onclick: event => { saved = saved === null ? '' : null; event.currentTarget.setAttribute('aria-expanded', String(saved !== null)); lay() } }),
    act('pen', say('solid.draw_from_here'), { onclick: () => from(table.element.clientWidth < table.element.clientHeight * .9 ? SIZES.tall : SIZES.wide) }),
    bones && !piece.facts.bones && act('bones', bones.name, { onclick: () => sendOrKeep('draw', { idea: '', card: bones.id, sheet: which.sheet, settings: { solid: which.version } }) })
  ]

  const centimetres = () => (piece.facts.centimetres ?? []).map(side => Number(side.toFixed(1)))
  function measure() {
    const [longest] = [Math.max(...centimetres())]
    return h('label', { class: 'measure' }, h('span', {}, say('solid.longest')), h('input', { type: 'number', class: 'number', min: '0.5', max: '2000', step: '0.5', value: String(longest), onchange: async event => {
      const wanted = event.target.valueAsNumber
      if (wanted > 0 && wanted !== longest) await ask_('size_solid', { ...which, centimetres: Math.min(Math.max(wanted, .5), 2000) })
      else event.target.value = String(longest)
    } }), h('span', {}, 'cm'), h('span', { class: 'quiet' }, centimetres().join(' × ')))
  }

  const hands = () => h('div', { class: 'hands', role: 'radiogroup', 'aria-label': say('solid.hand') }, ...['turn', 'lamp'].map(which => h('label', { class: 'opt', 'data-pen': 'ring' },
    h('input', { type: 'radio', name: 'solid-hand', checked: (table.element.dataset.hand ?? 'turn') === which, onchange: () => table.hand(which) }), h('span', {}, say(`solid.hand.${which}`)))))

  const poses = () => h('div', { class: 'poses', role: 'group', 'aria-label': say('solid.poses') }, ...['', ...Object.keys(given.poses)].map(one => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(one === pose), onclick: () => { pose = one; table.pose(one ? given.poses[one] : null); lay() } }, one ? say(`stage.pose.${one}`) : say('solid.straight'))))

  const keep = kind => async () => {
    const kept = await ask_('save_solid', { ...which, kind })
    if (kept) { saved = kept.file; lay() }
  }
  const ways = () => saved ? [h('p', {}, say('solid.saved', { file: saved.split(/[\\/]/).at(-1) })), h('button', { type: 'button', class: 'key low', onclick: () => ask_('show_saved', { file: saved }) }, say('solid.reveal'))] : [
    h('button', { type: 'button', class: 'way', onclick: keep('glb') }, h('b', {}, 'GLB'), h('span', {}, say('solid.glb'))),
    h('button', { type: 'button', class: 'way', onclick: keep('stl') }, h('b', {}, 'STL'), h('span', {}, say(piece.facts.closed === false ? 'solid.stl_open' : 'solid.stl'))),
    given?.blender && desk.offers.has('open_solid_in_blender') && h('button', { type: 'button', class: 'way', onclick: () => ask_('open_solid_in_blender', which) }, h('b', {}, 'Blender'), h('span', {}, say('solid.blender')))
  ]

  function lay() {
    below.classList.toggle('saving', saved !== null)
    below.replaceChildren(...(saved !== null ? ways() : [centimetres().length && measure(), given && Object.keys(given.poses).length > 0 && poses(), hands()]).filter(Boolean))
  }
  lay()
  ask('open_turntable', which).then(({ ok, result }) => { if (ok) { given = result; lay() } })
  return { head: head.filter(Boolean), view: h('div', { class: 'view' }, table.element), below }
}
