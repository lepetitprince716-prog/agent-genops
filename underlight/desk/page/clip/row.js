import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, filmOf, nameOf, pictureAt, show } from '../state.js'
import { sendOrKeep } from '../actions.js'
import { act } from '../sign.js'
import { arrow, icon } from '../icons.js'
import { field } from '../knobs/ruler.js'
import { back, choices } from './choices.js'
import { begun } from '../begun.js'

const MOST = 8, USUAL = 2
const inside = (file, type) => { const parts = file.replace(/ \[\w+\]$/, '').split('/'), name = parts.pop(); return `/view?${new URLSearchParams({ filename: name, subfolder: parts.join('/'), type: / \[output\]$/.test(file) ? 'output' : type })}` }

/** Pictures in the order in which they are seen, with the seconds between them. */
export function rowOver(version, name, width, card, away) {
  const made = filmOf(version) && version.card === card.id ? version : null
  const seen = (sheet, id, file) => ({ given: { ...sheet !== desk.sheet.id && { sheet }, version: id }, src: pictureAt(nameOf(sheet, id), file, 640), seconds: USUAL })
  const again = pose => {
    const its = pose.sheet ? desk.sheets.find(({ id }) => id === pose.sheet) : desk.sheet.versions.find(({ id }) => id === pose.version), { seconds, ...given } = pose
    return { given, seconds, src: pose.file ? inside(pose.file, 'input') : pictureAt(nameOf(pose.sheet ?? desk.sheet.id, pose.version), its?.picture && !pose.sheet ? its.picture : its?.file ?? '', 640) }
  }
  const first = filmOf(version) && desk.sheet.versions.find(({ id, picture }) => id === version.source && picture) || version
  const work = begun('rowOn', name + version.picture)
  let row = work.had?.row ?? (made ? made.settings.poses.map(again) : [seen(desk.sheet.id, first.id, first.picture)]), picked = -1, choosing = null

  const strip = h('div', { class: 'row-of' })
  const chosen = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true, onchange: async () => { for (const file of chosen.files) await bring(file); chosen.value = '' } })
  const changed = () => { lie(); choosing?.draw() }
  const add = pose => { if (row.length < MOST) { row = [...row, pose]; picked = -1; changed() } }

  async function bring(file) {
    const form = new FormData()
    form.append('image', file)
    form.append('subfolder', 'underlight')
    const answer = await fetch('/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) { desk.closed = !answer; return show() }
    const { subfolder, name } = await answer.json()
    add({ given: { file: `${subfolder}/${name}` }, src: URL.createObjectURL(file), seconds: USUAL })
  }

  function move(from, to) {
    const pose = row[from]
    row = row.toSpliced(from, 1).toSpliced(to, 0, pose)
    picked = to
    changed()
  }

  function pose(its, place) {
    const open = place === picked
    return h('div', { class: `pose ${open ? 'picked' : ''}`, style: `--a:${its.shape ?? 1.4}` },
      h('button', { type: 'button', 'aria-expanded': String(open), 'aria-label': say('clip.picture', { number: place + 1 }), onclick: () => { picked = open ? -1 : place; lie() } }, h('img', { src: its.src, alt: '', onload: ({ target }) => { its.shape = target.naturalWidth / target.naturalHeight; target.closest('.pose').style.setProperty('--a', its.shape) } })),
      open && h('div', { class: 'acts' }, place > 0 && act('back', say('clip.earlier'), { onclick: () => move(place, place - 1) }), row.length > 1 && act('undo', say('clip.take_out'), { onclick: () => { row = row.toSpliced(place, 1); picked = -1; changed() } })))
  }

  function gap(its) {
    const knob = { name: say('clip.between'), low: 1, high: 5, step: .5 }
    const turn = to => { its.seconds = Math.min(knob.high, Math.max(knob.low, to)); its.mine = true; number.write(its.seconds); number.input.value = its.seconds; gap.classList.add('knob-held'); choosing.time(); choosing.keep() }
    const number = field({ knob, typed: turn, nudge: steps => turn(its.seconds + steps * knob.step) })
    const by = steps => h('button', { type: 'button', class: 'step', 'aria-label': say(steps < 0 ? 'clip.shorter' : 'clip.longer'), onclick: () => turn(its.seconds + steps * knob.step) }, icon(steps < 0 ? 'less' : 'plus'))
    number.write(its.seconds)
    const gap = h('div', { class: `gap knob ${its.mine ? 'knob-held' : ''}` }, arrow(), h('div', { class: 'knob-top' }, by(-1), number.element, by(1)), h('span', { class: 'quiet' }, say('clip.unit')))
    return gap
  }

  function lie() {
    strip.classList.toggle('long', row.length > 4)
    strip.replaceChildren(...row.flatMap((its, place) => [pose(its, place), place < row.length - 1 && gap(its)]).filter(Boolean), ...(row.length < 2 ? [arrow(), h('button', { type: 'button', class: 'empty-pose', onclick: () => chosen.click() }, say('clip.next_picture'))] : []))
  }

  const here = () => desk.sheet.versions.filter(one => one.picture && one.state === 'done' && !filmOf(one)).map(one => seen(desk.sheet.id, one.id, one.picture)).reverse()
  const others = () => desk.sheets.filter(one => one.id !== desk.sheet.id && one.picture).slice(0, 24).map(one => seen(one.id, one.picture, one.file))
  const tray = h('div', { class: 'tray', role: 'group', 'aria-label': say('clip.from_where') }, h('button', { type: 'button', class: 'bring', onclick: () => chosen.click() }, say('clip.bring')),
    ...[...here(), ...others()].map(one => h('button', { type: 'button', 'aria-label': say('clip.add'), onclick: () => add({ ...one }) }, h('img', { src: one.src, alt: '', loading: 'lazy' }))), chosen)

  const poses = () => row.map(({ given, seconds }) => ({ ...given, seconds }))
  lie()
  // an address made of a file lives only as long as the page
  const lasting = ({ given, src, seconds, mine }) => ({ given, seconds, mine, src: given.file ? inside(given.file, 'input') : src })
  choosing = choices(card, made, { work: { had: work.had, keep: ({ its }) => work.keep({ its, row: row.map(lasting) }) }, hint: say('clip.row_hint'), more: () => [tray], own: () => ({ poses: poses() }), pictures: () => row.map(({ src }) => src), ready: () => row.length > 1, go: given => sendOrKeep('draw', { ...given, sheet: desk.sheet.id }, true) })
  return { beside: choosing.place, picture: h('div', { class: 'parts' }, h('div', { class: 'head' }, act('back', say('desk.never_mind'), { class: 'away', onclick: () => back(away) })), strip) }
}
