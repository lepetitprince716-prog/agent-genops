import { fill, h } from '../dom.js'
import { ask, say, spoken } from '../server.js'
import { act, kept, pictureAt, school, show, start } from './state.js'
import { choice, main, paper, quiet, sheet, slip } from './parts.js'

const PICTURES = /\.(png|jpe?g|webp|bmp|gif|tiff?|avif)$/i
/** What people who trained before have lying beside their pictures. */
const BESIDE = /(\.(txt|caption)|(^|\/)metadata\.jsonl)$/i
const AT_ONCE = 4
const SHOWN = 40
const SHOWN_NARROW = 15
const room = () => innerWidth < 560 ? SHOWN_NARROW : SHOWN
const byHand = matchMedia('(pointer: coarse)').matches

export const edge = data => data.id
  ? { fact: say('training.page.count', { count: data.pictures.length }), pictures: data.pictures.slice(0, 5).map(picture => pictureAt(data, picture, 160)) }
  : {}

export function draw(place, data) {
  if (data.id) return void fill(place, [spoken(), 'there', data.id, data.pictures.length, data.stage, school.dropped?.sent, room()], () => there(data))
  const { dropped, aim } = school
  fill(place, [spoken(), 'new', dropped?.key, dropped?.sent, aim, data.cannot, school.busy, room()], () => blank(data))
}

function blank(data) {
  const { dropped, aim } = school
  if (data.cannot) return sheet('choose', {}, paper(h('p', { class: 'large' }, data.cannot.say), h('p', {}, say('training.page.cannot'))))
  const sending = dropped?.sent !== undefined
  const count = dropped?.files.length ?? 0
  const { fewest, enough } = data.wanted[aim]
  const amount = count && say(`training.amount.${aim}.${count < fewest ? 'few' : count < enough ? 'some' : 'enough'}`, { kept: count, fewest, enough })
  return sheet('choose', {
    share: sending ? dropped.sent / count : null,
    beside: [dropped && !sending && quiet(say(byHand ? 'training.page.other_pictures' : 'training.page.other_folder'), pick)],
    foot: [
      h('p', {}, count ? say('training.page.yours') : ''),
      count ? main(say(sending ? 'training.page.sending' : 'training.page.use'), hand, sending) : main(say(byHand ? 'training.page.pick_pictures' : 'training.page.pick'), pick)
    ]
  },
  h('div', { class: 'choosing' },
    h('div', { class: `drop ${count ? 'full' : ''}`, ondragover: event => { event.preventDefault(); event.currentTarget.classList.add('over') }, ondragleave: event => event.currentTarget.classList.remove('over'), ondrop: drop },
      count ? h('div', { class: 'pile' }, ...dropped.files.slice(0, room()).map((file, n) => h('img', { src: dropped.urls[n], alt: file.name })), count > room() && h('span', {}, `+${count - room()}`))
        : paper(h('p', { class: 'large' }, say(byHand ? 'training.page.here' : 'training.page.drop')), h('p', {}, say('training.page.copies')))),
    h('div', { class: 'about-it' },
      slip({ id: 'name', placeholder: say('training.page.name'), 'aria-label': say('training.page.name'), maxlength: '60', oninput: event => { school.name = event.target.value } }, school.name),
      h('fieldset', {}, h('legend', { class: 'unseen' }, say('training.page.aim')),
        ...['style', 'character'].map(kind => choice('aim', say(`training.page.aim.${kind}`), say(`training.page.aim.${kind}.about`), aim === kind, () => { school.aim = kind; show() }))),
      h('p', { class: 'amount' }, amount || say('training.page.amount', { fewest, enough })),
      dropped?.others > 0 && h('p', { class: 'soft' }, say('training.page.not_pictures', { count: dropped.others })))))
}

function there(data) {
  const sending = school.dropped?.sent !== undefined
  return sheet('choose', {
    share: sending ? school.dropped.sent / school.dropped.files.length : null,
    foot: [h('p', {}, data.terms), !data.run && main(say('training.page.more'), pick, sending)]
  },
  h('div', { class: 'choosing' },
    h('div', { class: 'drop full', ondragover: event => event.preventDefault(), ondrop: event => !data.run && drop(event) }, h('div', { class: 'pile' }, ...data.pictures.slice(0, room()).map(picture => h('img', { src: pictureAt(data, picture, 256), alt: '', loading: 'lazy' })), data.pictures.length > room() && h('span', {}, `+${data.pictures.length - room()}`))),
    h('div', { class: 'about-it' },
      h('p', { class: 'large' }, say('training.page.chosen', { name: data.name, count: data.pictures.length })), h('p', {}, data.base),
      data.refused.length > 0 && h('div', { class: 'soft' }, h('p', {}, say('training.page.refused')), ...data.refused.slice(0, 12).map(refused => h('p', {}, `${refused.file} · ${refused.why}`))))))
}

/** A folder can be chosen, or dropped anywhere on the paper. Both end here. */
export function pick() {
  const field = h('input', { type: 'file', webkitdirectory: !byHand, multiple: true, accept: byHand ? 'image/*' : null })
  field.onchange = () => take([...field.files], field.files[0]?.webkitRelativePath.split('/')[0] ?? '')
  field.click()
}

async function drop(event) {
  event.preventDefault()
  event.currentTarget.classList.remove('over')
  const entries = [...event.dataTransfer.items].map(item => item.webkitGetAsEntry?.()).filter(Boolean)
  const files = (await Promise.all(entries.map(inside))).flat()
  take(files, entries.length === 1 && entries[0].isDirectory ? entries[0].name : '')
}

async function inside(entry) {
  if (entry.isFile) return [await new Promise((found, lost) => entry.file(file => found(Object.assign(file, { inside: entry.fullPath })), lost))]
  const reader = entry.createReader(), found = []
  for (let some; (some = await new Promise((read, lost) => reader.readEntries(read, lost))).length;) found.push(...some)
  return (await Promise.all(found.map(inside))).flat()
}

function take(all, folder = '') {
  const files = all.filter(file => PICTURES.test(file.name) && !file.name.startsWith('.')).sort((one, other) => one.name.localeCompare(other.name, undefined, { numeric: true }))
  if (!files.length) {
    school.trouble = { code: 'training_no_pictures', facts: { folder: folder || '-' }, say: '', repairs: [] }
    return show()
  }
  school.dropped?.urls.forEach(URL.revokeObjectURL)
  school.trouble = null
  school.dropped = { key: `${files.length} ${files[0].name} ${files.at(-1).name} ${files.at(-1).size}`, files, beside: all.filter(file => BESIDE.test(file.name)), others: all.filter(file => !PICTURES.test(file.name) && !BESIDE.test(file.name)).length, urls: files.slice(0, SHOWN).map(file => URL.createObjectURL(file)) }
  school.name ||= folder
  school.data.id ? hand() : show()
}

async function hand() {
  const { dropped, name, aim, data } = school
  const batch = Array.from(crypto.getRandomValues(new Uint8Array(8)), value => value.toString(16).padStart(2, '0')).join('')
  const waiting = [...dropped.beside, ...dropped.files]
  dropped.sent = 0
  show()
  const carry = async () => {
    for (let file; (file = waiting.shift());) {
      const answer = await fetch(`/underlight/training/incoming/${batch}?${new URLSearchParams({ name: file.name, folder: (file.inside ?? file.webkitRelativePath).split('/').at(-2) ?? '' })}`, { method: 'POST', headers: { 'X-Underlight': '1' }, body: file })
      if (!answer.ok) throw new Error(String(answer.status))
      if (!BESIDE.test(file.name)) dropped.sent++
      show()
    }
  }
  try {
    await Promise.all(Array.from({ length: AT_ONCE }, carry))
  } catch {
    delete dropped.sent
    const alive = await ask('open_training', { blank: true })
    school.closed = Boolean(alive.closed)
    if (alive.ok) school.trouble = { code: 'training_not_handed_over', facts: {}, say: '', repairs: [] }
    return show()
  }
  const begun = await act('train_dropped', { batch, name, aim, training: data.id ?? '' })
  if (!begun) { delete dropped.sent; return show() }
  school.dropped = null
  if (data.id) { school.here = 'look'; return show() }
  await start(begun.training)
}

export const enough = data => kept(data).length > 0
