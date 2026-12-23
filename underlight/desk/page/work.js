import { $, fill, h } from './dom.js'
import { say, spoken } from './server.js'
import { desk, drawnFromWords, onlyWords, show, top, turnedSince, view } from './state.js'
import { drawsAtOnce, isBusy, turn } from './live.js'
import { again, answered, changer, choose, copyLetter, draw, drawWith, forget, goOn, stop } from './actions.js'
import { openDrawer } from './drawer.js'
import { controls } from './controls.js'
import { giveBack, isTurned, presets, set, takeBack, takes as time, wordOf } from './dials.js'
import { choosePicture } from './colours/drop.js'
import { cost, openEnvelope, pair } from './envelopes.js'
import { comesFirst, held, toolOn } from './taking.js'
import { act, besideSlip } from './table.js'
import { choicesOf, pickedFor } from './moved/moved.js'

const form = $('work')

/** A slip to write on. An empty one shows where to begin; the first one of an empty desk is yellow even so. */
function slip(id, field, go, change) {
  const text = h('textarea', { id, name: field, rows: 1, oninput: event => { desk[field] = event.target.value; change?.(); show() }, onkeydown: event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); go() }
  } })
  const place = h('div', { onclick: () => text.focus() }, text)
  return { place, text, show(words, about, kind) {
    if (text.value !== words) text.value = words
    if (text.placeholder !== about) text.placeholder = about
    text.setAttribute('aria-label', about.split('\n')[0])
    place.className = `${kind} ${words ? '' : 'empty'}`
    fit(text)
  } }
}

/** Firefox has no `field-sizing`. */
function fit(text) {
  if (CSS.supports('field-sizing', 'content')) return
  text.style.height = 'auto'
  text.style.height = `${text.scrollHeight}px`
}

const idea = slip('words', 'words', () => press().go?.(), () => { desk.unsent = true; if (desk.words.trim()) turn({ idea: desk.words }) })
const next = slip('next', 'next', () => press().go?.())
const head = h('div', { class: 'top' }), body = h('div', { class: 'told' }), rows = h('div', { class: 'rows' }), before = h('div', { class: 'before' }), say_ = h('div', { class: 'say' }), foot = h('div', { class: 'foot' }), ways = h('div', { class: 'ways' })
$('notes').after(head, idea.place, before, body, rows, say_, foot, ways)
form.onsubmit = event => { event.preventDefault(); press().go?.() }

const isDrawing = () => ['waiting', 'drawing'].includes(top()?.state)

/** The one button. It says what happens. */
function press() {
  const version = top(), begun = drawnFromWords(version), card = held()
  if (card) {
    if (!version?.picture) return { says: say('desk.blank.pick'), go: choosePicture }
    const doing = comesFirst(card) ?? card
    return { says: doing === card ? say('desk.draw') : doing.name, go: () => drawWith(doing, { idea: writes(doing) ? desk.next.trim() : '', model: desk.kind ?? '', settings: pickedFor(doing) }), off: writes(doing) && !desk.next.trim() }
  }
  if (!version) return { says: say('desk.draw'), go: () => desk.words.trim() ? draw() : idea.text.focus() }
  if (isDrawing()) return { says: say('desk.stop'), go: () => stop(desk.sheet.id) }
  if (desk.next.trim()) return changer() ? { says: say('desk.change_it'), go: goOn } : begun ? { says: say('desk.redraw_all'), go: goOn } : { go: () => openEnvelope('change') }
  if (desk.unsent && begun) return { says: say(isTurned() ? 'desk.draw_like_this' : 'desk.redraw_all'), go: draw, off: !desk.words.trim() }
  return version.state === 'done' && 'seed' in version.settings ? { says: say('desk.again'), go: again } : {}
}

const writes = card => card.models.some(model => model.writing)

/** One button for good: made anew between press and release, it would swallow the press that ends the typing of a number. */
const key = h('button', { type: 'button', class: 'key', onclick: () => press().go?.() })
const button = () => key.textContent && key

/** Whoever opens the values wants to see them on the tools too, until they leave everything to the AI again. */
const deeper = depth => { if ((desk.depth === 'first') !== (depth === 'first')) choose({ depth }) }

const tune = () => h('div', { class: 'acts hold' }, act('tune', say('desk.tune'), { onclick: () => { Object.assign(desk, { turning: true, open: '' }); show(); deeper('more') } }))

view(() => {
  form.hidden = desk.firstStart
  if (form.hidden) return
  const version = top(), begun = drawnFromWords(version), card = held(), tool = toolOn()
  const kind = !desk.opened ? 'none' : desk.connecting ? 'connect' : desk.turning ? 'dials' : card ? 'hand' : tool ? 'tool' : version ? 'made' : 'rest'
  const classes = document.body.classList
  classes.toggle('dials', kind === 'dials')
  classes.toggle('connect', kind === 'connect')
  classes.toggle('taken', kind === 'hand')
  form.classList.toggle('pegged', kind === 'rest')
  if (['rest', 'dials', 'connect', 'hand'].includes(kind) || classes.contains('noted')) form.dataset.lamp = 1
  else delete form.dataset.lamp

  const shows = { idea: kind === 'rest' || Boolean(begun && begun === version && ['made', 'dials'].includes(kind)), next: ['made'].includes(kind) || kind === 'dials' && Boolean(version) || kind === 'hand' && Boolean(version?.picture) && writes(comesFirst(card) ?? card) }
  const arriving = Object.values(desk.tasks).some(task => task.state === 'running')
  const waits = arriving && desk.waiting && desk.waiting.given.sheet === (desk.sheet?.id ?? '') && !desk.unsent

  idea.place.hidden = !shows.idea
  if (shows.idea) idea.show(desk.words, kind === 'rest' ? desk.card !== desk.cards.find(onlyWords) && desk.card.example ? desk.card.example : say('desk.blank') : say('desk.title.words'), kind === 'rest' ? 'slip first' : 'said')
  const inside = kind === 'rest' ? null : head
  if (inside && idea.place.parentElement !== head) head.prepend(idea.place)
  if (!inside && idea.place.parentElement === head) head.after(idea.place)

  if (desk.writing && kind === 'rest') { desk.writing = false; idea.text.focus({ preventScroll: true }) }
  head.className = `top ${['made', 'dials'].includes(kind) ? 'wraps' : ''}`
  fill(headRest, [spoken(), kind, desk.card?.id, card, tool, version?.idea, begun?.id, begun === version, Object.keys(desk.touched).length, Boolean(desk.letGo), desk.sheet?.id], () => tops(kind, card, tool, version, begun))
  before.hidden = kind !== 'hand' && kind !== 'tool'
  fill(before, [spoken(), kind, card, tool, version?.id, tool && version?.picture, card && comesFirst(card)?.id, desk.kind, card && pickedFor(card)], () => kind === 'hand' ? taken(card, version) : kind !== 'tool' ? [] : tool === 'slipOn' ? besideSlip : h('p', { class: 'line quiet' }, toolCard(tool)?.line))

  const since = turnedSince(begun === version ? begun : null), prompt = since.prompt?.to ?? (since.idea ? '' : version?.prompt), who = since.prompt && since.prompt.by !== 'person' ? since.prompt.by : version?.written_by
  body.hidden = !(version && ['made', 'dials'].includes(kind) && who && prompt)
  fill(body, [spoken(), body.hidden, prompt, who], () => body.hidden ? [] : [
    h('p', { class: 'quiet' }, say('desk.wrote', { who })),
    h('button', { type: 'button', class: 'prompt', lang: 'en', 'aria-expanded': 'false', onclick: ({ currentTarget }) => { if (!String(getSelection())) currentTarget.setAttribute('aria-expanded', currentTarget.getAttribute('aria-expanded') === 'false') } }, prompt)
  ])
  rows.hidden = kind !== 'dials'
  if (!isBusy()) fill(rows, kind === 'dials' ? [spoken(), desk.card, desk.touched, desk.model, desk.unsent, version?.id, version?.state, begun?.settings, begun?.given_back, begun?.turned, desk.words === begun?.idea, desk.brought, desk.sheet?.outside, time()] : '', () => kind === 'dials' ? controls() : [])

  const { says = '', off } = press()
  if (key.textContent !== says) key.textContent = says
  key.disabled = Boolean(off || desk.sending)
  say_.hidden = !(shows.next || kind === 'dials' || kind === 'made')
  next.place.hidden = !shows.next
  if (shows.next) next.show(desk.next, card ? card.example ?? say('desk.next') : isDrawing() ? say('desk.meanwhile') : !begun ? say('desk.what') : say('desk.next'), 'slip')
  if (next.place.parentElement !== say_) say_.prepend(next.place)
  fill(sayRest, [spoken(), say_.hidden, kind, Boolean(begun), Boolean(says), Boolean(waits), desk.quick, desk.atOnce], () => say_.hidden ? [] : waits ? later() : [kind === 'made' && begun && tune(), kind === 'dials' && begun && desk.quick && whenToDraw(), button()])

  foot.hidden = !(kind === 'rest' || kind === 'hand' && !shows.next)
  fill(foot, foot.hidden ? '' : [spoken(), kind, Boolean(says), Boolean(waits), desk.card, desk.touched, desk.model], () => foot.hidden ? [] : kind === 'rest' ? waits ? later() : [shapes(), button()] : [version ? h('span') : act('pictures', say('desk.mine'), { onclick: () => openEnvelope('mine') }), button()])
  ways.hidden = kind !== 'connect'
  fill(ways, ways.hidden ? '' : [spoken(), desk.letterOut, desk.letterText, !desk.words.trim(), desk.offers.has('list_ai')], () => ways.hidden ? [] : connect())
})

/** Where a picture takes a moment only, letting go of a ruler can be enough. */
const whenToDraw = () => h('div', { class: 'at-once', role: 'radiogroup' }, ...[[true, 'cards.at_once'], [false, 'cards.at_once.not']].map(([on, key]) => h('label', { class: 'opt', 'data-pen': 'ring' },
  h('input', { type: 'radio', name: 'at-once', checked: Boolean(desk.atOnce) === on, onchange: () => drawsAtOnce(on) }), h('span', {}, say(key)))))

const headRest = h('div', { class: 'contents' }), sayRest = h('div', { class: 'contents' })
head.append(headRest)
say_.append(sayRest)

const toolCard = tool => desk.cards.find(card => Object.values(card.takes).includes({ slipOn: 'mark', lampOn: 'lamps', lettersOn: 'poster', coloursOn: 'areas' }[tool]))

const undo = () => desk.letGo && act('undo', say('desk.take_back'), { onclick: takeBack })

function tops(kind, card, tool, version, begun) {
  const away = () => { desk.hand = desk.kind = ''; show() }
  if (kind === 'rest') return [h('h2', {}, h('label', { for: 'words' }, desk.card === desk.cards.find(onlyWords) ? say('desk.title.words') : desk.card.name)), tune()]
  if (kind === 'hand') return [h('h2', {}, card.name), h('div', { class: 'acts' }, act('back', say('desk.never_mind'), { onclick: away }))]
  if (tool === 'slipOn' && kind === 'tool') return h('h2', {}, say('desk.title.inside'))
  if (kind === 'tool') return h('h2', {}, toolCard(tool)?.name ?? say('desk.save'))
  if (!['made', 'dials'].includes(kind)) return []
  return [
    begun !== version && version?.idea && version.idea !== desk.sheet.title && h('span', { class: 'said' }, version.idea),
    kind === 'made' ? [begun && tune(), undo()] : h('div', { class: 'acts' },
      undo(),
      act('back', say('cards.give_back_all'), { onclick: () => { desk.turning = false; if (Object.keys(desk.touched).length || desk.model) giveBack([...Object.keys(desk.touched), 'model']); show(); deeper('first') } }),
      act('inside', say('desk.in_comfy'), { href: `/${desk.sheet ? `?underlight=${desk.sheet.id}` : ''}`, target: 'underlight-editor' }))
  ]
}

/** A card in the hand that needs a picture first, or one touch and no tool. */
function taken(card, version) {
  const doing = comesFirst(card)
  const kinds = (doing ?? card).models
  if (version?.picture && !kinds.some(({ id }) => id === desk.kind)) desk.kind = kinds.length > 1 ? kinds[0].id : ''
  return [
    h('p', { class: 'line' }, doing ? say('desk.first_this', { card: doing.name }) : card.line),
    !version?.picture && h('div', { class: 'large' }, pair(card)),
    version?.picture && kinds.length > 1 && h('div', { class: 'several', role: 'group', 'aria-label': (doing ?? card).name }, ...kinds.map(one => h('button', { type: 'button', class: 'opt', 'data-pen': 'ring', 'aria-pressed': String(one.id === desk.kind), onclick: () => { desk.kind = one.id; show() } }, one.name))),
    ...version?.picture && !doing ? choicesOf(card) : [],
    version?.picture && !doing && cost(card)
  ]
}

const later = () => [h('p', { class: 'line' }, say('desk.when_ready')), h('button', { type: 'button', class: 'key low', onclick: forget }, say('desk.never_mind'))]

const SHAPE = { wide: [28, 19], square: [20, 20], tall: [15, 21] }

/** The three shapes. Every other size is a number of one's own. */
function shapes() {
  const shape = presets().find(preset => preset.id === 'shape')
  if (!shape) return h('span')
  const now = wordOf(shape)
  return h('div', { class: 'shapes', role: 'radiogroup', 'aria-label': shape.name }, ...Object.entries(SHAPE).filter(([name]) => name in shape.options).map(([name, [width, height]]) => h('label', { class: 'opt', 'data-pen': 'ring' },
    h('input', { type: 'radio', name: 'shape', value: name, checked: name === now, onchange: () => set(shape.stands_for[name]) }), h('i', { style: `width:${width}px;height:${height}px` }), h('span', {}, shape.options[name]))))
}

function connect() {
  const answer = h('textarea', { id: 'answer', rows: 1, placeholder: say('desk.answer'), 'aria-label': say('desk.answer'), oninput: () => { go.hidden = !answer.value.trim(); place.classList.toggle('empty', !answer.value) } })
  const place = h('div', { class: 'slip empty', onclick: () => answer.focus() }, answer)
  const go = h('button', { type: 'button', class: 'key', hidden: true, onclick: () => answered(answer.value) }, say('desk.draw'))
  return [
    desk.offers.has('list_ai') && h('div', {}, h('h2', {}, say('desk.title.hands')), h('p', { class: 'quiet' }, say('desk.hands')), h('button', { type: 'button', class: 'key', onclick: () => openDrawer('ai') }, say('desk.ai.connect'))),
    h('div', {}, h('h2', {}, say('desk.title.chats')), h('p', { class: 'quiet' }, say(desk.letterOut ? desk.letterText ? 'desk.copy.by_hand' : 'desk.copied' : 'desk.chats')),
      desk.letterText && h('textarea', { id: 'letter', class: 'letter', readOnly: true, rows: 3, onfocus: event => event.target.select() }, desk.letterText),
      h('button', { type: 'button', class: 'key', disabled: !desk.words.trim(), onclick: () => copyLetter() }, say('desk.copy')), place, go)
  ]
}
