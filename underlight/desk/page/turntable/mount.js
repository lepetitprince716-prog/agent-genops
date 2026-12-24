import { act as ask_, drawWith } from '../actions.js'
import { h } from '../dom.js'
import { drawPens } from '../pens.js'
import { ask, say } from '../server.js'
import { act } from '../sign.js'
import { desk, nameOf, pictureAt } from '../state.js'
import { setUp } from '../stage/mount.js'
import { turntable } from './turntable.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('turntable.css', import.meta.url).href }))

const SIZES = { wide: [1216, 832], tall: [832, 1216] }, SIDES = ['wide', 'high', 'deep'], TOLD = 5000
/** Poses in which the skin of a made figure often shows a fault. */
const FLAWS = { wave: 'arm', reach_up: 'arm', crouch: 'coat' }

export const solidOf = version => version?.state === 'done' ? version.pieces?.find(piece => piece.kind === 'model' && /\.glb$/i.test(piece.file)) : null

/** How it was left, so that another size or a look elsewhere does not turn it back. */
let last = null

/** What stands in the place of the picture when a version is a solid thing: `head` its verbs, `view` the thing itself, `below` what one turns. */
export function solidOn(version) {
  const piece = solidOf(version), which = { sheet: desk.sheet.id, version: version.id }, name = nameOf(which.sheet, which.version)
  const before = last?.name === name ? { ...last.table.left(), pose: last.pose() } : null
  const table = turntable({ file: piece.file, cover: pictureAt(name, version.picture, 1280), about: say('solid.about', { name: desk.sheet.title }), shown: piece.facts.shown, from: before, ready: () => lay(), failed: () => { flat = true; lay() } })
  const bones = desk.cards.find(card => Object.values(card.takes).includes('solid'))
  let given = null, flat = false, pose = before?.pose ?? '', saving = false, saved = '', blender = '', wrong = 0
  last = { name, table, pose: () => pose }

  const from = async size => {
    const seen = await ask_('draw_from_here', { ...which, camera: table.camera(size), lamp: table.lamp(), size, pose })
    if (seen) await setUp('', '', seen)
  }
  const saver = act('save', say('desk.save'), { 'aria-expanded': 'false', onclick: () => { saving = !saving; saved = ''; lay() } })
  const head = [
    saver,
    act('pen', say('solid.draw_from_here'), { onclick: () => from(table.element.clientWidth < table.element.clientHeight * .9 ? SIZES.tall : SIZES.wide) }),
    bones && !piece.facts.bones && piece.facts.legs === 2 && act('bones', bones.name, { onclick: () => drawWith(bones, { settings: { solid: which.version } }) })
  ]

  const centimetres = () => (pose && table.metres()?.map(side => side * 100) || (piece.facts.centimetres ?? [])).map(side => Number(side.toFixed(1)))

  async function resize(field, place) {
    const now = centimetres(), wanted = field.valueAsNumber, times = wanted / now[place], longest = Math.max(...piece.facts.centimetres) * times
    if (wanted === now[place]) return
    if (given && longest >= given.longest[0] && longest <= given.longest[1]) return ask_('size_solid', { ...which, centimetres: longest })
    field.value = String(now[place])
    clearTimeout(wrong)
    wrong = setTimeout(() => { wrong = 0; lay() }, TOLD)
    lay()
  }
  const measure = () => h('div', { class: 'lengths' }, ...centimetres().map((side, place) => h('label', {}, h('span', {}, say(`solid.${SIDES[place]}`)), h('input', {
    type: 'number', class: 'number', min: '0.1', step: '0.1', value: String(side), onfocus: event => event.target.select(), onchange: event => resize(event.target, place), onkeydown: event => { if (event.key === 'Enter') event.target.blur() }
  }))), h('span', {}, 'cm'))

  const hands = () => h('div', { class: 'hands', role: 'radiogroup', 'aria-label': say('solid.hand') }, ...['turn', 'lamp'].map(which => h('label', { class: 'opt', 'data-pen': 'ring' },
    h('input', { type: 'radio', name: 'solid-hand', checked: table.element.dataset.hand === which, onchange: () => table.hand(which) }), h('span', {}, say(`solid.hand.${which}`)))))

  const poses = () => h('div', { class: 'poses', role: 'group', 'aria-label': say('solid.poses') }, ...['', ...Object.keys(given.poses)].map(one => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(one === pose), onclick: () => { pose = one; stand(); lay() } }, one ? say(`stage.pose.${one}`) : say('solid.straight'))))
  const stand = () => table.pose(pose && given ? given.poses[pose] : null)

  const keep = kind => async () => {
    const kept = await ask_('save_solid', { ...which, kind, pose })
    if (kept) { saved = kept.file; lay() }
  }
  async function toBlender() {
    blender = 'solid.blender_opens'
    lay()
    const opened = await ask_('open_solid_in_blender', { ...which, pose })
    blender = opened ? 'solid.blender_open' : ''
    lay()
  }
  const way = (title, words, onclick) => h('button', { type: 'button', class: 'way', onclick }, h('b', {}, title), h('span', {}, words))
  const ways = () => h('div', { class: 'saves', role: 'group', 'aria-label': say('desk.save') }, ...saved ? [h('p', {}, say('solid.saved', { file: saved.split(/[\\/]/).at(-1) })), h('button', { type: 'button', class: 'key low', onclick: () => ask_('show_saved', { file: saved }) }, say('solid.reveal'))]
    : blender ? [h('p', { role: 'status' }, say(blender))]
      : [
          way('GLB', say('solid.glb'), keep('glb')),
          way('STL', say(piece.facts.closed === false ? 'solid.stl_open' : 'solid.stl'), keep('stl')),
          given?.blender && desk.offers.has('open_solid_in_blender') && way('Blender', say('solid.blender'), toBlender)
        ].filter(Boolean))

  const changedThere = () => h('div', { class: 'there' }, h('span', {}, say('solid.blender_changed')), h('button', { type: 'button', class: 'key low', onclick: async event => { const key = event.currentTarget; key.disabled = true; await ask_('bring_solid_from_blender', { sheet: which.sheet }); key.disabled = false } }, say('solid.blender_bring')))

  const below = h('div', { class: 'below' }), over = h('div', { class: 'saver' }), flaw = h('p', { class: 'flaw', role: 'status' })
  table.element.append(flaw)
  function lay() {
    saver.setAttribute('aria-expanded', String(saving))
    flaw.textContent = flat ? say('solid.flat') : FLAWS[pose] ? say(`solid.flaw.${FLAWS[pose]}`) : ''
    over.replaceChildren(...saving ? [ways()] : [])
    below.replaceChildren(...[
      given?.in_blender === 'changed' && changedThere(), given && Object.keys(given.poses).length > 0 && poses(), centimetres().length === 3 && measure(),
      wrong ? h('span', { class: 'limits', role: 'status' }, say('solid.range', { low: given.longest[0], high: given.longest[1] })) : !flat && hands()
    ].filter(Boolean))
    drawPens()
  }
  async function hear() {
    const { ok, result } = await ask('open_turntable', which)
    if (!ok) return
    given = result
    if (blender === 'solid.blender_open' && !given.in_blender) blender = ''
    if (pose) stand()
    lay()
  }
  const back = () => table.element.isConnected ? hear() : removeEventListener('focus', back)
  addEventListener('focus', back)
  lay()
  hear()
  return { head: head.filter(Boolean), view: h('div', { class: 'view' }, table.element, over), below }
}
