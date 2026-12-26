import { h } from '../dom.js'
import { say, size } from '../server.js'
import { face, original } from './tiles.js'
import { closer } from './closer.js'

const inside = { style, base, picture }

/** One thing, shown large, with what can be done with it. */
export function about(place, item, with_) {
  const kind = item.what ?? 'picture'
  place.replaceChildren(h('div', { class: 'one' },
    h('button', { type: 'button', class: 'quiet back', onclick: with_.back }, say('drawers.back')),
    h('figure', {}, item.face ? around(kind, item, with_, h('img', { src: face(item, 1920), alt: item.says ?? item.name, width: item.width || null, height: item.height || null })) : say('drawers.no_picture')),
    h('div', {}, ...inside[kind](item, with_).filter(Boolean))))
}

const near = item => ({ item, src: original(item), small: face(item, 1920), alt: item.says ?? item.name, wide: item.width, high: item.height })

/** A picture can be looked at from near, and from there the ones beside it too. */
function around(kind, item, { state, pick }, img) {
  if (kind !== 'picture') return img
  const step = by => { const place = state.items.findIndex(({ id }) => id === now) + by, one = state.items[place]; if (!one) return null; now = one.id; return near(one) }
  let now = item.id
  return h('button', { type: 'button', class: 'larger', 'aria-label': say('drawers.larger'), onclick: () => { now = item.id; closer(near(item), { step, closed: ({ item: last }) => { if (last.id !== item.id) pick(last) } }) } }, img)
}

const part = (title, ...inside) => h('section', {}, h('p', { class: 'soft' }, title), ...inside)

function style(item, { act, given, state, wear, choose, back, drawWith }) {
  const worn = state.styles.find(known => known.name === item.file)
  const own = given.alone?.named && !item.only_words && item.file.includes('.')
  const strength = h('input', { type: 'range', min: '0', max: '2', step: '0.05', value: String(worn?.strength ?? item.strength ?? 1), id: 'strength', onchange: () => { if (own) keep() }, oninput: () => { shown.value = Number(strength.value).toFixed(2); if (worn) wear(item, Number(strength.value)) } })
  const shown = h('output', { for: 'strength' }, Number(strength.value).toFixed(2))
  const called = own && h('input', { type: 'text', id: 'called', maxlength: '80', value: item.name, onchange: () => keep() })
  const keep = () => act('name_thing', { id: item.id, name: called.value.trim() === item.name ? item.own : called.value.trim(), strength: Number(strength.value) }, ({ name = '' }) => { item.own = name; if (name) item.name = name; given.alone.named() })
  // on the desk a file that is no style has no use; a node of ComfyUI may load it
  if (item.helper && !given.choose && !worn) return [h('h2', {}, item.name), h('p', {}, say('drawers.group.helper')), ...file(item, act, given)]
  const fits = item.state !== 'other'
  return [
    called ? h('label', { class: 'called' }, h('span', { class: 'soft' }, say('drawers.own_name')), called) : h('h2', {}, item.name),
    item.good_for && h('p', { class: 'soft' }, item.good_for),
    !fits && h('p', {}, say('drawers.needs', { model: item.needs || say('drawers.another_model') })),
    !fits && given.drawWith && item.choice && h('button', { type: 'button', class: 'main', onclick: () => drawWith({ model: item.choice, base: '', styles: [{ name: item.file, strength: item.strength ?? 1 }] }) }, say('drawers.draw_with.model', { model: item.needs })),
    (fits || own) && !item.only_words && h('div', { class: 'strong' }, h('label', { for: 'strength' }, say(own ? 'drawers.usual' : 'drawers.strength')), strength, shown),
    (fits || worn) && h('div', { class: 'acts' }, given.choose
      ? h('button', { type: 'button', class: 'main', onclick: () => choose({ file: item.file, strength: Number(strength.value) }) }, say('drawers.choose'))
      : given.wear && (worn
        ? h('button', { type: 'button', class: 'main', onclick: () => { wear(item, null); item.worn = false; back() } }, say('drawers.take_off'))
        : h('button', { type: 'button', class: 'main', onclick: () => { wear(item, Number(strength.value)); item.worn = true; back() } }, say('drawers.put_on')))),
    item.triggers.length > 0 && part(say(item.only_words ? 'drawers.only_words' : item.triggers_sure ? 'drawers.trigger' : 'drawers.trigger.maybe'), h('p', {}, item.triggers.join('\n')), fits && given.wear && !item.only_words && h('p', { class: 'soft' }, say('drawers.trigger.added'))),
    ...(item.only_words ? [] : file(item, act, given))
  ]
}

function base(item, { act, given, choose, drawWith }) {
  const draws = given.drawWith && item.way !== 'nodes' && item.way !== 'in_hand'
  return [
    h('h2', {}, item.name),
    given.choose && h('button', { type: 'button', class: 'main', onclick: () => choose({ file: item.file }) }, say('drawers.choose')),
    draws && h('button', { type: 'button', class: 'main', onclick: () => drawWith({ model: item.choice, base: item.way === 'same_kind' ? item.file : '' }) }, say('drawers.draw_with')),
    !given.choose && !draws && h('p', {}, say(`drawers.group.${item.way}`)),
    ...file(item, act, given)
  ]
}

const file = (item, act, given) => [
  h('p', { class: 'soft' }, [item.made_for && say('drawers.made_for', { model: item.made_for }), item.maker && say('drawers.maker', { name: item.maker }), size(item.bytes)].filter(Boolean).join(' · ')),
  h('div', { class: 'row' },
    item.page && h('a', { class: 'quiet button', href: item.page, target: '_blank', rel: 'noreferrer' }, say('drawers.its_page')),
    h('button', { type: 'button', class: 'quiet', onclick: () => act('show_in_folder', { id: item.id }, () => {}) }, say('drawers.show_folder')),
    !given.choose && h('button', { type: 'button', class: 'quiet', onclick: () => act('use_thing', { id: item.id, do: 'put_away' }) }, say('drawers.put_away')))
]

function picture(item, { act, given, choose, note }) {
  const copy = h('div', { class: 'copy', hidden: true })
  const use = (what, more = {}) => act('use_thing', { id: item.id, do: what, ...more })
  const share = with_words => act('use_thing', { id: item.id, do: 'share', with_words }, ({ name }) => { copy.hidden = true; note(say('drawers.share.done', { name }), { do: 'show_in_folder', with: {}, say: say('drawers.show_folder') }) })
  copy.append(...[
    h('p', {}, say('drawers.share.clean')), item.how && h('p', {}, say('drawers.share.lines')), item.how && h('pre', { tabindex: '0' }, item.how),
    h('div', { class: 'acts' }, h('button', { type: 'button', class: 'main', onclick: () => share(false) }, say('drawers.share.plain')), item.how && h('button', { type: 'button', onclick: () => share(true) }, say('drawers.share.with')))
  ].filter(Boolean))
  const made = [item.base, ...item.styles.map(style => [style.name, style.strength].filter(Boolean).join(' '))].filter(Boolean)
  return [
    given.choose && h('button', { type: 'button', class: 'main', onclick: () => choose({ file: item.file }) }, say('drawers.choose')),
    !given.choose && h('div', { class: 'acts' },
      h('button', { type: 'button', class: 'main', onclick: () => use('carry_on') }, say('drawers.carry_on')),
      item.again && h('button', { type: 'button', onclick: () => use('again') }, say('drawers.again')),
      h('button', { type: 'button', onclick: () => { copy.hidden = !copy.hidden } }, say('drawers.share'))),
    copy,
    item.idea && part(say('drawers.idea'), h('p', { class: 'long' }, item.idea)),
    item.words && item.words !== item.idea && part(item.written_by ? say('drawers.words.by', { name: item.written_by }) : say('drawers.words'), h('p', { class: 'long', tabindex: '0' }, item.words)),
    made.length > 0 && part(say('drawers.made_with'), h('p', {}, made.join('\n'))),
    !item.idea && !item.words && h('p', { class: 'soft' }, say('drawers.silent')),
    h('div', { class: 'row' },
      !given.choose && item.again && item.seed !== null && h('button', { type: 'button', class: 'quiet', onclick: () => use('again', { same: true }) }, say('drawers.again.same')),
      h('button', { type: 'button', class: 'quiet', onclick: () => act('show_in_folder', { id: item.id }, () => {}) }, say('drawers.show_folder')),
      !given.choose && h('button', { type: 'button', class: 'quiet', onclick: () => use('put_away') }, say('drawers.put_away')))
  ]
}
