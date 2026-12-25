import { $, composes, fill, h } from '../dom.js'
import { say, spoken } from '../server.js'
import { act, kept, pictureAt, reply, school, show } from './state.js'
import { copy, main, quiet, sheet, slip } from './parts.js'

export function edge(data) {
  const all = kept(data), written = all.filter(picture => picture.words).length
  return { fact: written ? say('training.page.words.count', { count: written }) : '' }
}

/** Somebody who has written every line so far goes on by hand, also when they come back tomorrow. */
const byHand = data => school.writer ? school.writer === 'me' : kept(data).some(picture => picture.words) && kept(data).every(picture => !picture.words || picture.by === 'person')

/** Who writes is asked once, before a picture is shown to anybody. */
export function draw(place, data) {
  const all = kept(data), written = all.filter(picture => picture.words)
  const writing = data.busy?.kind === 'training_words'
  const blank = all.filter(picture => !picture.words)
  const asked = blank.length > 0 && !data.run && !writing && (school.asking || !data.may_be_seen && !written.length && !school.writer)
  if (asked) return void fill(place, [spoken(), 'who', data.id, data.describer, blank.length], () => who(data, all, blank))
  if (!place.querySelector('.written') || place.dataset.of !== `${data.id} ${spoken()}`) {
    place.dataset.of = `${data.id} ${spoken()}`
    fill(place, [data.id, spoken(), 'cards', Date.now()], () => sheet('words', { share: 0, beside: [quiet(say('training.page.words.other_writer'), () => { school.asking = true; show() })], foot: [] }, h('div', { class: 'example' }), h('div', { class: 'written' })))
  }
  const share = all.length ? written.length / all.length : 0
  const line = place.querySelector('.line')
  line.style.setProperty('--share', share)
  line.hidden = share === 1
  place.querySelector('.beside').hidden = !blank.length || writing || Boolean(data.run)
  fill(place.querySelector('.example'), [school.writer, school.copied, data.shared, data.shared_means, data.notes, written.length > 0 && example(written)?.number, example(written)?.words, writing, data.may_be_seen], () => top(data, written))
  const cards = place.querySelector('.written')
  const known = new Map([...cards.children].map(card => [card.dataset.number, card]))
  const wanted = all.map(picture => known.get(String(picture.number)) ?? h('figure', { 'data-number': String(picture.number) }))
  if (wanted.length !== cards.children.length || wanted.some((card, n) => card !== cards.children[n])) cards.replaceChildren(...wanted)
  all.forEach((picture, n) => fill(wanted[n], [picture, Boolean(data.run), school.writing === picture.number], () => card(data, picture)))
  const wishes = data.run ? 0 : all.filter(picture => picture.wish).length
  const toAi = wishes > 0 || blank.length > 0 && data.may_be_seen && !byHand(data)
  const onward = () => { school.here = 'train'; show() }
  fill(place.querySelector('footer'), [spoken(), data.id, blank.length, all.length, wishes, data.may_be_seen, writing, school.copied, toAi, Boolean(data.run)], () => [
    h('p', {}, wishes ? say('training.page.words.wishes', { count: wishes }) : blank.length ? say('training.page.words.left', { left: blank.length, count: written.length }) : ''),
    wishes > 0 && !blank.length && quiet(say('training.page.words.without'), onward),
    !data.run && (writing ? main(say('training.page.words.writing'), null, true)
      : toAi ? main(say(school.copied ? 'training.page.words.copied' : 'training.page.words.copy'), () => letter(data))
        : main(say('training.page.words.use'), onward, blank.length > 0))
  ])
}

function who(data, all, blank) {
  const paths = [['ai', () => choose(data, true)], data.describer && ['here', () => choose(data, false)], ['me', () => { Object.assign(school, { writer: 'me', asking: false }); write(blank[0].number) }]].filter(Boolean)
  return sheet('words', {}, h('div', { class: 'who' },
    h('img', { src: pictureAt(data, blank[0], 1024), alt: '' }),
    h('div', {}, h('p', { class: 'large' }, blank.length < all.length ? say('training.page.words.rest', { left: blank.length }) : say('training.page.words.why')), ...paths.map(([path, go]) => h('button', { type: 'button', class: 'path', onclick: go }, h('span', { class: 'word' }, say(`training.page.words.${path}`)), h('span', { class: 'about' }, say(`training.page.words.${path}.about`)))))))
}

async function choose(data, yes) {
  Object.assign(school, { writer: yes ? 'ai' : 'here', asking: false })
  const waits = school.questions.find(question => question.do === 'train_words' && question.given.training === data.id)
  if (waits) await reply(waits, yes)
  await act('train_let_see', { training: data.id, yes })
  if (!yes && !await act('train_words', { training: data.id, describer: true })) { school.writer = ''; show() }
}

/** One of the first handful, but not the one that lies right below it. */
const example = written => written.filter(picture => picture.by !== 'person').slice(0, 6).at(-1) ?? written.at(-1)

/** What is said and what is left unsaid, shown on one of their own pictures. */
function top(data, written) {
  const one = example(written)
  const by_hand = school.copied === false
  const letter = (data.may_be_seen && !one || by_hand) && h('div', { class: 'to-ai' }, h('p', { class: 'large' }, say('training.page.words.tell_ai')), h('p', { class: 'letter', id: 'letter', tabindex: '0' }, sentence(data)), by_hand && h('p', {}, say('training.page.words.by_hand')))
  return [letter, one && h('div', { class: 'told' }, h('img', { src: pictureAt(data, one, 768), alt: '' }),
    h('div', {}, h('p', { class: 'soft' }, say('training.page.words.said')), h('p', { class: 'book' }, one.words), one.means && h('p', { class: 'soft' }, one.means)),
    h('div', {}, h('p', { class: 'soft' }, say(`training.page.words.unsaid.${data.aim}`)), h('p', { class: data.shared && 'book' }, data.shared || say(`training.page.words.unsaid.${data.aim}.any`)), data.shared_means && h('p', { class: 'soft' }, data.shared_means), ...data.notes.map(note => h('p', { class: 'warn' }, note))))]
}

const sentence = data => say('training.page.words.letter', { name: data.name, id: data.id })

async function letter(data) {
  school.copied = await copy(sentence(data))
  show()
  if (!school.copied) queueMicrotask(() => { const text = $('letter'); if (text) getSelection().selectAllChildren(text) })
}

function write(number) {
  school.writing = number
  show()
  setTimeout(() => document.querySelector('.written textarea')?.focus(), 30)
}

function card(data, picture) {
  const open = () => write(picture.number)
  const image = h('img', { src: pictureAt(data, picture, 384), alt: say('training.page.picture', { number: picture.number }), loading: 'lazy', style: `aspect-ratio: ${picture.width} / ${picture.height}` })
  if (school.writing === picture.number && !data.run) {
    const field = slip({ placeholder: say('training.page.words.write'), 'aria-label': say('training.page.picture', { number: picture.number }), onkeydown: event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); event.target.blur() } if (event.key === 'Escape') { event.target.dataset.left = '1'; school.writing = 0; show() } }, onblur: event => save(data, picture, event.target) }, picture.wish || picture.words)
    return [image, field]
  }
  const mine = picture.by === 'person' && picture.words && !picture.wish
  return [image,
    h('button', { type: 'button', class: `says ${mine || picture.wish ? 'mine' : ''} ${picture.words || picture.wish ? '' : 'blank'}`, disabled: Boolean(data.run), onclick: open }, picture.wish || picture.words || say('training.page.words.none')),
    picture.wish && h('p', { class: 'soft' }, picture.words ? `${say('training.page.words.till_then')} ${picture.words}` : say('training.page.words.waits')),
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
    const next = byHand(school.data) && !document.activeElement?.closest('.written, footer, .edge') && kept(school.data).find(other => other.number > picture.number && !other.words && !other.wish)
    if (next) write(next.number)
  } else show()
}
