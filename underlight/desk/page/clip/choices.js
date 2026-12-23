import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, nameOf, show, view } from '../state.js'
import { act as send, copyLetter, sendOrKeep } from '../actions.js'
import { button, ruler, styled } from '../finish/beside.js'
import { drawPens } from '../pens.js'
import { size } from '../tasks.js'
import { inTwo } from '../names.js'
import { act } from '../sign.js'
import { toolOn } from '../taking.js'

styled()

/** What was chosen for a picture and not made yet, by the picture and the card. It lies there again when one comes back. */
const begun = new Map()

let voice = null
view(() => { if (voice && !['movesOn', 'rowOn'].includes(toolOn())) { if (desk.speaks === voice) desk.speaks = null; voice = null } })

/**
 * Everything that is chosen before a clip is made: the sentence, how, how long, how large. What the person touched is yellow and theirs;
 * the rest is what the clip on the table was made with, or what was tested.
 * `more` gives the caller's own rows and, as `beside`, what stands next to the ways. `ready` says whether there is something to begin with, `go(given)` begins.
 */
export function choices(card, made, { hint, more = () => [], beside = () => null, own = () => ({}), pictures, ready = () => true, go }) {
  const place = h('div', { class: 'moves' }), key = `${nameOf(desk.sheet.id, desk.sheet.now)}/${card.id}`
  const held = Object.fromEntries((made?.touched ?? []).filter(name => name !== 'model' && name in made.settings).map(name => [name, made.settings[name]]))
  const its = begun.get(key) ?? { words: made?.idea ?? '', mine: held, way: made?.touched.includes('model') ? made.choice : null }
  if (desk.next.trim()) its.words = desk.next
  desk.next = ''
  begun.set(key, its)
  const words = h('textarea', { name: 'moves', rows: 1, placeholder: say('clip.like'), 'aria-label': say('clip.words'), oninput: () => { its.words = words.value; paint() }, onkeydown: event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); begin() }
  } })
  const slip = h('div', { class: 'slip', onclick: () => words.focus() }, words), rest = h('div', { class: 'moves' }), begins = button(card.name, begin), first = begins.querySelector('small')
  words.value = its.words
  place.append(slip, h('div', { class: 'under-words' }, h('p', { class: 'hint quiet' }, hint), act('plug', say('clip.my_ai'), { onclick: () => words.value.trim() ? copyLetter() : words.focus() })), rest)

  const model = () => card.models.find(({ id }) => id === (its.way ?? made?.choice ?? card.model)) ?? card.models[0]
  const offered = () => { const best = card.models.find(({ fit }) => !['card', 'memory'].includes(fit)) ?? card.models.at(-1); return card.models.filter(one => one.loads === best.loads || one === model()) }
  const same = () => made?.choice === model().id
  const value = (name, tested) => its.mine[name] ?? (made && (same() || !model().dials.some(({ id }) => id === name)) ? made.settings[name] : undefined) ?? tested
  const set = (name, to) => { if (to === null) delete its.mine[name]; else its.mine[name] = to }
  const settings = () => Object.fromEntries(Object.entries(its.mine).filter(([name]) => card.settings.some(({ id, only_for: only = [model().id] }) => id === name && only.includes(model().id)) || model().dials.some(({ id }) => id === name)))

  const wanted = () => ({ idea: words.value.trim(), card: card.id, model: its.way ?? '', settings: { ...settings(), ...own() } })

  function begin() {
    if (!words.value.trim() || !ready()) return words.focus()
    begins.disabled = true
    Promise.resolve(go(wanted())).then(drawn => { if (drawn) begun.delete(key) }).finally(() => { begins.disabled = false })
  }

  function paint() {
    first.textContent = model().fetch ? say('desk.get_first', { size: size(model().fetch) }) : ''
    slip.classList.toggle('empty', !words.value)
    begins.disabled = !words.value.trim() || !ready()
  }

  let asked = 0
  async function time() {
    const mine = ++asked, answer = await ask('time_to_move', { card: card.id, model: model().id, settings: { ...made && same() ? made.settings : {}, ...settings(), ...own() } })
    if (mine !== asked) return
    const told = answer.ok ? answer.result.seconds : 0, count = told < 90 ? Math.max(5, Math.round(told / 5) * 5) : Math.round(told / 60)
    detail.replaceChildren(h('span', {}, inTwo(model().name).behind.split(/[,，、]/)[0]), h('span', {}, !model().lacks && told ? say(told < 90 ? 'desk.about.seconds' : 'desk.about.minutes', { count }) : ''))
  }
  const detail = h('span', { class: 'quiet detail', role: 'status' })

  function draw() {
    const known = name => card.settings.find(({ id }) => id === name), long = known('seconds'), large = known('size'), round = known('loop'), goesRound = (round.only_for ?? [model().id]).includes(model().id)
    const number = dial => {
      const best = dial.tested ?? dial.default, now = value(dial.id, best)
      return ruler({ ...dial, tested: best, ...dial.id === 'cfg' && { ends: ['clip.cfg.low', 'clip.cfg.high'] } }, its.mine[dial.id] ?? (now === best ? null : now), to => { set(dial.id, to); time() }, draw)
    }
    const deep = desk.depth === 'first' ? [] : model().dials.filter(({ tried }) => !tried)
    rest.replaceChildren(...[
      ...more(draw),
      h('div', { class: 'ways-of' }, h('div', { class: 'several', role: 'group', 'aria-label': say('cards.dial.model') }, ...offered().map(one => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(one === model()), onclick: () => { its.way = one.id; draw() } }, inTwo(one.name).wish))), beside(draw)),
      h('div', { class: 'rulers' }, long && number(long), ...deep.map(number), h('div', { class: `several may ${'size' in its.mine ? 'yours' : ''}`, role: 'group', 'aria-label': large.name }, h('span', { class: 'quiet' }, large.name), ...Object.entries(large.options).map(([id, name]) =>
        h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(id === value('size', large.default)), onclick: () => { set('size', id); draw() } }, name)),
        goesRound && h('label', { class: `goes-round ${'loop' in its.mine ? 'yours' : ''}` }, h('input', { type: 'checkbox', checked: Boolean(value('loop', round.default)), onchange: event => { set('loop', event.target.checked); draw() } }), h('span', {}, round.name)))),
      h('div', { class: 'start' }, detail, begins)
    ].filter(Boolean))
    paint()
    time()
    queueMicrotask(drawPens)
  }
  voice = desk.speaks = {
    said: () => Boolean(words.value.trim()) && ready(), does: card.name, pictures,
    letter: () => send('write_letter', { idea: words.value.trim(), card: card.id, model: model().id }),
    answered: async answer => {
      const its = wanted()
      if (await sendOrKeep('take_answer', { ...its, sheet: desk.sheet.id, answer, written_for: model().id })) begun.delete(key)
    }
  }
  draw()
  if (!its.words && matchMedia('(pointer: fine)').matches) setTimeout(() => words.focus({ preventScroll: true }))
  return { place, draw, time }
}

/** One step back: from the talk with an AI to what was chosen, from there to the picture. */
export function back(away) {
  if (!desk.connecting) return away()
  Object.assign(desk, { connecting: false, letterOut: false })
  show()
}
