import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk } from '../state.js'
import { copyLetter } from '../actions.js'
import { button, ruler, styled } from '../finish/beside.js'
import { drawPens } from '../pens.js'
import { size } from '../tasks.js'
import { act } from '../sign.js'

styled()

/** "Carefully (Wan 2.2, 20 steps)" is a wish and what stands behind it. The wish is what one chooses from. */
const parts = name => { const [, wish, behind] = name.match(/^(.*?)\s*[（(](.*)[)）]$/) ?? [, name, '']; return { wish, behind } }

/**
 * Everything that is chosen before a clip is made: the sentence, how, how long, how large. What the person touched is yellow and theirs;
 * the rest is what the clip on the table was made with, or what was tested.
 * `starts` are more rows of the caller, `ready` says whether there is something to begin with, `go(given)` begins.
 */
export function choices(card, made, { hint, more = () => [], ready = () => true, go }) {
  const place = h('div', { class: 'moves' })
  const mine = Object.fromEntries((made?.touched ?? []).filter(name => name !== 'model' && name in made.settings).map(name => [name, made.settings[name]]))
  let way = made?.touched.includes('model') ? made.choice : null, told = ''
  const words = h('textarea', { name: 'moves', rows: 1, placeholder: card.example, 'aria-label': say('clip.words'), oninput: () => { desk.next = words.value; paint() }, onkeydown: event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); begin() }
  } })
  const slip = h('div', { class: 'slip', onclick: () => words.focus() }, words), rest = h('div', { class: 'moves' }), begins = button(card.name, begin)
  words.value = desk.next || made?.idea || ''
  place.append(slip, h('p', { class: 'hint quiet' }, hint), rest)

  const model = () => card.models.find(({ id }) => id === (way ?? made?.choice ?? card.model)) ?? card.models[0]
  const same = () => made?.choice === model().id
  const value = (name, tested) => mine[name] ?? (made && (same() || !model().dials.some(({ id }) => id === name)) ? made.settings[name] : undefined) ?? tested
  const set = (name, to) => { if (to === null) delete mine[name]; else mine[name] = to }
  const settings = () => Object.fromEntries(Object.entries(mine).filter(([name]) => card.settings.some(({ id }) => id === name) || model().dials.some(({ id }) => id === name)))

  function begin() {
    if (!words.value.trim() || !ready()) return words.focus()
    begins.disabled = true
    Promise.resolve(go({ idea: words.value.trim(), card: card.id, model: way ?? '', settings: settings() })).finally(() => { begins.disabled = false })
  }

  function paint() {
    slip.classList.toggle('empty', !words.value)
    begins.disabled = !words.value.trim() || !ready()
  }

  async function time() {
    const answer = await ask('time_to_move', { card: card.id, model: model().id, settings: { ...made && same() ? made.settings : {}, ...settings(), ...more.settings?.() } })
    told = answer.ok ? answer.result.seconds : 0
    const { behind } = parts(model().name), count = told < 90 ? Math.max(5, Math.round(told / 5) * 5) : Math.round(told / 60)
    detail.replaceChildren(h('span', {}, behind), h('span', {}, model().lacks ? say('desk.lacks', { size: size(model().lacks) }) : told ? say(told < 90 ? 'desk.about.seconds' : 'desk.about.minutes', { count }) : ''))
  }
  const detail = h('span', { class: 'quiet detail', role: 'status' })

  function draw() {
    const own = name => card.settings.find(({ id }) => id === name), long = own('seconds'), large = own('size'), round = own('loop')
    const number = dial => ruler({ ...dial, tested: dial.tested ?? dial.default }, mine[dial.id] ?? (value(dial.id, dial.tested ?? dial.default) !== (dial.tested ?? dial.default) ? value(dial.id) : null), to => { set(dial.id, to); time() }, null, draw)
    const deep = desk.depth === 'first' ? [] : model().dials.filter(({ tried }) => !tried)
    rest.replaceChildren(...[
      ...more(draw),
      h('div', { class: 'several', role: 'group', 'aria-label': say('cards.dial.model') }, ...card.models.map(one => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(one === model()), onclick: () => { way = one.id; draw() } }, parts(one.name).wish))),
      h('div', { class: 'rulers' }, long && number(long), h('div', { class: `several may ${'size' in mine ? 'yours' : ''}`, role: 'group', 'aria-label': large.name }, h('span', { class: 'quiet' }, large.name), ...Object.entries(large.options).map(([id, name]) =>
        h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(id === value('size', large.default)), onclick: () => { set('size', id); draw() } }, name)),
        h('label', { class: `goes-round ${'loop' in mine ? 'yours' : ''}` }, h('input', { type: 'checkbox', checked: Boolean(value('loop', round.default)), onchange: event => { set('loop', event.target.checked); draw() } }), h('span', {}, round.name))), ...deep.map(number)),
      h('div', { class: 'start' }, detail, act('plug', say('clip.my_ai'), { onclick: () => words.value.trim() && copyLetter({ idea: words.value.trim(), card: card.id, sheet: desk.sheet.id, settings: { ...settings(), ...more.settings?.() } }, model().id) }), begins)
    ].filter(Boolean))
    paint()
    time()
    queueMicrotask(drawPens)
  }
  draw()
  return { place, draw }
}
