import { $, fill, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { act, kept, pictureAt, school, show } from './state.js'
import { copy, main, quiet, sheet, slip } from './parts.js'

export function edge(data) {
  const all = kept(data), written = all.filter(picture => picture.words).length
  return { fact: written ? say('training.page.words.count', { count: written }) : '' }
}

/** Who writes is asked once, before a picture is shown to anybody. */
export function draw(place, data) {
  const all = kept(data), written = all.filter(picture => picture.words)
  const asked = data.may_be_seen === null && !written.length && !school.writer
  const writing = data.busy?.kind === 'training_words'
  if (asked) return void fill(place, [spoken(), 'who', data.id, data.describer], () => who(data, all))
  if (!place.querySelector('.written') || place.dataset.of !== `${data.id} ${spoken()}`) {
    place.dataset.of = `${data.id} ${spoken()}`
    fill(place, [data.id, spoken(), 'cards', Date.now()], () => sheet('words', { share: 0, beside: [], foot: [] }, h('div', { class: 'example' }), h('div', { class: 'written' })))
  }
  const share = all.length ? written.length / all.length : 0
  const line = place.querySelector('.line')
  line.style.setProperty('--share', share)
  line.hidden = share === 1
  fill(place.querySelector('.example'), [school.writer, school.copied, data.shared, data.shared_means, data.notes, written.length > 0 && example(written)?.number, example(written)?.words, writing, data.may_be_seen], () => top(data, written))
  const cards = place.querySelector('.written')
  const known = new Map([...cards.children].map(card => [card.dataset.number, card]))
  const wanted = all.map(picture => known.get(String(picture.number)) ?? h('figure', { 'data-number': String(picture.number) }))
  if (wanted.length !== cards.children.length || wanted.some((card, n) => card !== cards.children[n])) cards.replaceChildren(...wanted)
  all.forEach((picture, n) => fill(wanted[n], [picture, Boolean(data.run), school.writing === picture.number], () => card(data, picture)))
  const wishes = all.filter(picture => picture.wish).length
  fill(place.querySelector('footer'), [written.length, all.length, wishes, data.stage, data.may_be_seen, writing, school.copied, Boolean(data.run)], () => [
    h('p', {}, wishes ? say('training.page.words.wishes', { count: wishes }) : written.length < all.length ? say('training.page.words.left', { left: all.length - written.length, count: written.length }) : ''),
    wishes > 0 && data.may_be_seen && quiet(say('training.page.words.copy'), () => letter(data)),
    !data.run && (written.length < all.length && data.may_be_seen && !writing ? main(say(school.copied ? 'training.page.words.copied' : 'training.page.words.copy'), () => letter(data)) : main(say(writing ? 'training.page.words.writing' : 'training.page.words.use'), () => { school.here = 'train'; show() }, written.length < all.length))
  ])
}

function who(data, all) {
  const paths = [['ai', () => choose(data, true)], data.describer && ['here', () => choose(data, false)], ['me', () => { school.writer = 'me'; school.writing = all[0]?.number; show() }]].filter(Boolean)
  return sheet('words', { foot: [] }, h('div', { class: 'who' },
    h('img', { src: pictureAt(data, all[0], 1024), alt: '' }),
    h('div', {}, h('p', { class: 'large' }, say('training.page.words.why')), ...paths.map(([path, go]) => h('button', { type: 'button', class: 'path', onclick: go }, h('span', { class: 'word' }, say(`training.page.words.${path}`)), h('span', { class: 'about' }, say(`training.page.words.${path}.about`)))))))
}

async function choose(data, yes) {
  school.writer = yes ? 'ai' : 'here'
  await act('train_let_see', { training: data.id, yes })
  if (!yes) await act('train_words', { training: data.id, describer: true })
}

const example = written => written.find(picture => picture.by !== 'person') ?? written[0]

/** What is said and what is left unsaid, shown on one of their own pictures. */
function top(data, written) {
  const one = example(written)
  const by_hand = school.copied === false
  const letter = data.may_be_seen && (!one || by_hand) && h('div', { class: 'to-ai' }, h('p', { class: 'large' }, say('training.page.words.tell_ai')), h('p', { class: 'letter', id: 'letter', tabindex: '0' }, sentence(data)), by_hand && h('p', {}, say('training.page.words.by_hand')))
  return [letter, one && h('div', { class: 'told' }, h('img', { src: pictureAt(data, one, 768), alt: '' }),
    h('div', {}, h('p', { class: 'soft' }, say('training.page.words.said')), h('p', { class: 'large' }, one.words), one.means && h('p', { class: 'soft' }, one.means)),
    h('div', {}, h('p', { class: 'soft' }, say(`training.page.words.unsaid.${data.aim}`)), h('p', { class: 'large' }, data.shared || say(`training.page.words.unsaid.${data.aim}.any`)), data.shared_means && h('p', { class: 'soft' }, data.shared_means), ...data.notes.map(note => h('p', { class: 'warn' }, note))))]
}

const sentence = data => say('training.page.words.letter', { name: data.name, id: data.id })

async function letter(data) {
  school.copied = await copy(sentence(data))
  show()
  if (!school.copied) queueMicrotask(() => { const text = $('letter'); if (text) getSelection().selectAllChildren(text) })
}

function card(data, picture) {
  const open = () => { school.writing = picture.number; show(); queueMicrotask(() => queueMicrotask(() => document.querySelector('.written textarea')?.focus())) }
  const image = h('img', { src: pictureAt(data, picture, 384), alt: say('training.page.picture', { number: picture.number }), loading: 'lazy', style: `aspect-ratio: ${picture.width} / ${picture.height}` })
  if (school.writing === picture.number && !data.run) {
    const field = slip({ placeholder: say('training.page.words.write'), 'aria-label': say('training.page.picture', { number: picture.number }), onkeydown: event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); event.target.blur() } if (event.key === 'Escape') { event.target.dataset.left = '1'; school.writing = 0; show() } }, onblur: event => save(data, picture, event.target) }, picture.wish || picture.words)
    return [image, field]
  }
  const mine = picture.by === 'person' && picture.words && !picture.wish
  return [image,
    picture.wish && h('p', { class: 'idea' }, picture.wish), picture.wish && h('p', { class: 'soft' }, say('training.page.words.waits')),
    h('button', { type: 'button', class: `says ${mine ? 'mine' : ''} ${picture.words ? '' : 'blank'}`, disabled: Boolean(data.run), onclick: open }, picture.words || say('training.page.words.none')),
    picture.means && !picture.wish && h('p', { class: 'soft' }, picture.means),
    ...picture.notes.map(note => h('p', { class: 'warn' }, note))]
}

/** Written one, the next blank one opens by itself. */
async function save(data, picture, field) {
  if (field.dataset.left) return
  const text = field.value.trim()
  school.writing = 0
  if (text && text !== (picture.wish || picture.words)) {
    await act('change_words', { training: data.id, number: picture.number, text })
    const next = school.writer === 'me' && !document.activeElement?.closest('.written, footer, .edge') && kept(school.data).find(other => other.number > picture.number && !other.words && !other.wish)
    if (next) { school.writing = next.number; show(); setTimeout(() => document.querySelector('.written textarea')?.focus(), 30) }
  } else show()
}
