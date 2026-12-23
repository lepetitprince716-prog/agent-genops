import { fill, h } from '../dom.js'
import { say, sentences, spoken } from '../server.js'
import { act, kept, pictureAt, school, show } from './state.js'
import { grow, main, quiet, sheet } from './parts.js'
import { pick } from './choose.js'

const TWINS = ['copy', 'near_copy', 'mirror']

export function edge(data) {
  if (!data.pictures.length) return {}
  const out = data.pictures.length - kept(data).length
  return { fact: out ? say('training.page.out.count', { count: out }) : say('training.page.all_in'), pictures: kept(data).slice(5, 10).map(picture => pictureAt(data, picture, 160)) }
}

export function draw(place, data) {
  const copying = data.busy?.kind === 'training_pictures' ? data.busy : null
  fill(place, [spoken(), data.id, data.pictures.map(picture => [picture.number, picture.kept]), data.doubts, Boolean(copying), Boolean(data.run), data.stage], () => {
    const fixed = Boolean(data.run)
    const reasons = Map.groupBy ? Map.groupBy(data.doubts, doubt => doubt.number) : data.doubts.reduce((all, doubt) => all.set(doubt.number, [...all.get(doubt.number) ?? [], doubt]), new Map())
    const known = new Map(data.pictures.map(picture => [picture.number, picture]))
    const copies = data.doubts.filter(doubt => doubt.code === 'copy' && known.get(doubt.number)?.kept).map(doubt => doubt.number)
    return sheet('look', {
      share: copying ? copying.done / copying.total : null,
      beside: [!fixed && !copying && quiet(say('training.page.more'), pick)],
      foot: [h('p', {}, data.amount), copying ? main(say('training.page.copying'), null, true) : fixed ? null : main(say('training.page.look.use', { count: data.kept }), () => settle(data), !data.kept)]
    },
    data.refused.length > 0 && h('p', { class: 'soft refused' }, sentences(say('training.page.refused'), data.refused.slice(0, 3).map(refused => `${refused.file} · ${refused.why}`).join(' '), data.refused.length > 3 && `+${data.refused.length - 3}`)),
    reasons.size > 0 && h('div', { class: 'doubts' },
      h('div', { class: 'ask' }, h('p', { class: 'large' }, say(reasons.size > 1 ? 'training.page.look.doubts' : 'training.page.look.doubt', { count: reasons.size })), copies.length > 1 && !fixed && h('button', { type: 'button', onclick: () => act('train_check', { training: data.id, leave_out: copies }) }, say('training.page.look.copies', { count: copies.length }))),
      ...[...reasons].map(([number, found]) => doubt(data, known, known.get(number), found, fixed))),
    reasons.size > 0 && h('p', { class: 'large' }, say('training.page.look.rest', { count: data.pictures.length - reasons.size })),
    h('div', { class: 'tiles' }, ...data.pictures.filter(picture => !reasons.has(picture.number)).map(picture => tile(data, picture, fixed))))
  })
  if (copying) grow(place, copying.done / copying.total)
}

async function settle(data) {
  if (data.stage !== 'check' || await act('train_check', { training: data.id, done: true })) { school.here = 'words'; show() }
}

const turn = (data, picture) => act('train_check', { training: data.id, [picture.kept ? 'leave_out' : 'keep']: [picture.number] })

function doubt(data, known, picture, found, fixed) {
  const like = found.find(one => TWINS.includes(one.code))?.like
  return h('figure', { class: `doubt ${picture.kept ? '' : 'out'} ${like ? 'pair' : ''}` },
    h('div', {}, like && h('img', { src: pictureAt(data, known.get(like), 384), alt: '', loading: 'lazy' }), h('img', { src: pictureAt(data, picture, 384), alt: '', loading: 'lazy' }), !picture.kept && h('span', { class: 'tag' }, say('training.page.out'))),
    h('figcaption', {}, h('span', {}, sentences(...found.map(one => TWINS.includes(one.code) ? say(`training.page.look.${one.code}`) : one.why))),
      !fixed && h('button', { type: 'button', onclick: () => turn(data, picture) }, say(!picture.kept ? 'training.page.put_back' : like ? 'training.page.take_one' : 'training.page.take_out'))))
}

function tile(data, picture, fixed) {
  const image = h('img', { src: pictureAt(data, picture, 256), alt: say('training.page.picture', { number: picture.number }), loading: 'lazy', style: `aspect-ratio: ${picture.width} / ${picture.height}` })
  return h('button', { type: 'button', class: `tile ${picture.kept ? '' : 'out'}`, disabled: fixed, title: say(picture.kept ? 'training.page.take_out' : 'training.page.put_back'), onclick: () => turn(data, picture) }, image, h('span', { class: 'tag' }, say(picture.kept ? 'training.page.take_out' : 'training.page.out')))
}
