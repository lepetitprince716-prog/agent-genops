import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, filmOf, nameOf, pictureAt, show as showDesk, standsOn, top } from '../state.js'
import { act as must, putOnTop, sendOrKeep } from '../actions.js'
import { act } from '../sign.js'
import { icon } from '../icons.js'
import { drawPens } from '../pens.js'
import { slim } from '../knobs/slim.js'
import { choice } from '../tool/tool.js'
import { line } from '../moved/moved.js'
import { address } from '../clip/film.js'
import { Graded, RULERS, TONES, rests } from './rule.js'
import { discs, tones } from './tones.js'
import { circling } from './circling.js'
import { begun } from '../begun.js'

document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: new URL('grade.css', import.meta.url).href }))

const NAMES = [...RULERS, ...TONES.flatMap(tone => [`${tone}_hue`, `${tone}_strength`])], REST = Object.fromEntries(NAMES.map(name => [name, 0]))
const RESTS = { cube: '', cube_amount: 1, place: '', only_there: false }
const SMALL = 220, LENDERS = 14
const still = matchMedia('(prefers-reduced-motion: reduce)')
const full = said => ({ ...REST, ...said })
const same = (one, other) => NAMES.every(name => Math.abs(one[name] - other[name]) < .004 || name.endsWith('_hue') && !one[name.replace('hue', 'strength')] && !other[name.replace('hue', 'strength')])
const bytes = text => Uint8Array.from(atob(text), letter => letter.charCodeAt(0))

/** A picture or a clip in other colours, turned by hand while one looks at it. `beside` is for the sheet with the words. */
export function gradeOver(version, name, width, card, away) {
  const model = card.models.find(({ id }) => id === (filmOf(version) ? 'clip' : 'picture')), dials = Object.fromEntries(model.dials.map(dial => [dial.id, dial]))
  const looks = Object.entries(card.settings.find(({ id }) => id === 'look').stands_for).map(([id, said]) => ({ id, name: card.settings.find(({ id }) => id === 'look').options[id], said: full(said) }))
  const canvas = h('canvas', { role: 'img', 'aria-label': say('grade.stage') }), view = h('div', { class: 'view over grading' }), beside = h('div', { class: 'grades' })
  const stageActs = h('div', { class: 'acts' }), reason = h('p', { class: 'line quiet', hidden: true })
  let first = null, known = null, said = { ...REST }, start = { ...REST }, painter = null, thumbs = null, source = null
  let place = '', onlyThere = false, picked = false, circle = null, cube = null, amount = 1, lent = null, lending = false, saved = '', due = 0, closed = false, ready = false, mine = false
  const work = begun('gradeOn', name)

  const strip = tones(), wheels = discs(say, change => { Object.assign(said, change); turned() })
  const rulers = RULERS.map(id => {
    const { low, high, name, ends } = dials[id], one = slim({ name, back: say('grade.back'), ends, low, high, turned: value => { said[id] = value; turned() } })
    return { id, element: one.element, show: () => one.set(said[id], start[id]) }
  })
  const much = slim({ name: say('card.grade.knob.cube_amount'), back: say('grade.back'), low: 0, high: 1, turned: value => { amount = value; turned() } })

  function turned() {
    if (ready) work.keep({ said, start, place, onlyThere, cube: cube?.name, amount, lent })
    saved = ''
    tick()
    pressed()
  }
  function tick() {
    if (!due) due = requestAnimationFrame(() => { due = 0; paint() })
  }
  function paint() {
    if (!painter || closed) return
    painter.draw(said, amount)
    strip.show(canvas)
  }

  function put(next, from = next) {
    said = { ...full(next) }
    start = { ...full(from) }
    for (const ruler of rulers) ruler.show()
    wheels.set(said, start)
    turned()
  }

  /** Every look is the picture itself, worked out by the same rule. */
  function thumb(its) {
    const small = h('canvas', { width: thumbs.width, height: thumbs.height, 'aria-hidden': 'true' })
    thumbs.painter.draw(its, its === REST ? 0 : 1)
    small.getContext('2d').drawImage(thumbs.canvas, 0, 0)
    return small
  }

  const choices = () => [{ id: 'as_was', name: say('grade.as_was'), said: REST }, { id: 'tidy', name: say('grade.tidy'), said: full(known.tidy) }, ...looks, ...lent ? [{ id: 'like', name: say('grade.like'), said: full(lent.said) }] : []]
  const row = h('div', { class: 'looks', role: 'group', 'aria-label': say('card.grade.look') })

  /** The ring stays at the look one began with, however far the rulers went from there. */
  function pressed() {
    const all = [...row.querySelectorAll('.look[data-id]')], from = !cube && all.find(button => same(start, button.its))
    for (const button of all) button.setAttribute('aria-pressed', String(button === from)), button.classList.toggle('yours', mine)
    key.disabled = rests(said) && !cube && !known?.graded
    more.replaceChildren(...further())
    drawPens()
  }

  function lie() {
    if (!thumbs) return
    row.classList.toggle('lending', lending)
    row.replaceChildren(...lending ? lenders() : [
      ...choices().map(one => {
        const button = h('button', { type: 'button', class: 'look', 'data-id': one.id, onclick: () => { mine = true; if (one.id === 'as_was') cube = null, painter?.cube(null); put(one.said) } }, thumb(one.said), h('span', { 'data-pen': 'ring' }, one.name))
        button.its = one.said
        return button
      }),
      h('button', { type: 'button', class: 'look another', onclick: () => { lending = true; lie() } }, h('i', {}, icon('pictures')), h('span', {}, say('grade.like.pick')))
    ])
    pressed()
  }

  /** The pictures on the other sheets, and any file. */
  function lenders() {
    const others = [...desk.sheet.versions.filter(other => other.picture && other.id !== first && other.id !== version.id && other.card !== card.id).map(other => ({ sheet: desk.sheet.id, version: other.id, file: other.picture })), ...desk.sheets.filter(other => other.picture && other.id !== desk.sheet.id).map(other => ({ sheet: other.id, version: other.picture, file: other.file }))].slice(0, LENDERS)
    const file = h('input', { type: 'file', accept: 'image/*', hidden: true, onchange: () => { if (file.files[0]) lendFile(file.files[0]) } })
    return [
      h('button', { type: 'button', class: 'look another yours', 'aria-pressed': 'true', onclick: () => { lending = false; lie() } }, h('i', {}, icon('pictures')), h('span', { 'data-pen': 'ring' }, say('grade.like.pick'))),
      h('button', { type: 'button', class: 'look another', onclick: () => file.click() }, h('i', {}, icon('file')), h('span', {}, say('grade.like.file')), file),
      ...others.map(other => h('button', { type: 'button', class: 'look lender', 'aria-label': desk.sheets.find(({ id }) => id === other.sheet)?.title ?? '', onclick: () => lend({ sheet: other.sheet, version: other.version }) }, h('img', { alt: '', loading: 'lazy', src: pictureAt(nameOf(other.sheet, other.version), other.file, 320) })))
    ]
  }
  async function lendFile(file) {
    const form = new FormData()
    form.append('image', file)
    form.append('subfolder', 'underlight')
    const answer = await fetch('/api/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) return
    const { name, subfolder } = await answer.json()
    lend({ file: `${subfolder}/${name}` })
  }
  async function lend(other) {
    const found = await must('colours_like', { sheet: desk.sheet.id, version: first, other })
    if (!found) return
    lent = { other, said: found.said }
    lending = false
    put(found.said)
    lie()
    row.querySelector('[data-id=like]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' })
  }

  const file = h('input', { type: 'file', accept: '.cube', hidden: true, onchange: async () => {
    const given = file.files[0]
    file.value = ''
    if (given) layTable(await must('bring_cube', { name: given.name, text: await given.text() }))
  } })
  function layTable(table, much_ = 1) {
    if (!table) return
    cube = { name: table.cube, title: table.name }
    amount = much_
    painter?.cube({ size: table.size, low: table.low, high: table.high, values: new Uint16Array(bytes(table.values).buffer) })
    turned()
  }

  const more = h('div', { class: 'acts further' }), lastRow = h('div', { class: 'foot last-row' })
  function further() {
    much.set(amount, 1)
    if (circle) return [act('undo', say('slip.undo'), { onclick: () => circle.undo(), disabled: !circle.any }), act('check', say('grade.place.done'), { onclick: () => around(false) })]
    return [
      place && h('div', { class: 'several' }, ...['keeps', 'only'].map((words, only) => choice(say(`grade.place.${words}`), { chosen: Boolean(only) === onlyThere, yours: picked, onclick: () => { picked = true; where(Boolean(only)) } }))),
      place ? act('close', say('grade.place.off'), { onclick: () => { place = ''; painter?.place(null); turned() } }) : !filmOf(version) && act('circle', say('grade.place'), { onclick: () => around(true) }),
      cube ? h('div', { class: 'table' }, much.element, act('close', say('grade.cube.off'), { onclick: () => { cube = null; painter?.cube(null); turned() } })) : act('file', say('grade.cube'), { onclick: () => file.click() }),
      saved ? desk.offers.has('show_saved') && act('check', say('grade.saved'), { onclick: () => must('show_saved', { file: saved }) }) : !(rests(said) && !cube) && act('save', say('grade.cube.save'), { onclick: keepCube })
    ].filter(Boolean)
  }
  async function keepCube() {
    const kept = await must('save_cube', { sheet: desk.sheet.id, version: first, said: { ...said, ...cube && { cube: cube.name, cube_amount: amount } } })
    if (kept) saved = kept.file, pressed()
  }

  /** While a place is circled the picture lies still, and what it changes shows after every stroke. */
  function around(on) {
    if (!on) { circle?.element.remove(); circle = null } else {
      const its = desk.sheet.versions.find(({ id }) => id === first)
      circle = circling(its.width, its.height, async drawing => {
        const asked = circle, marked = drawing && await must('mark_drawn', { sheet: desk.sheet.id, version: first, drawing })
        if (circle !== asked && !marked) return
        place = marked?.mark ?? ''
        await where(onlyThere)
      })
      view.append(circle.element)
      circle.element.focus({ preventScroll: true, focusVisible: false })
    }
    view.classList.toggle('being-circled', on)
    pressed()
  }
  async function where(only) {
    onlyThere = only
    if (!place) painter?.place(null)
    else {
      const asked = place + only, found = await must('share_of_place', { sheet: desk.sheet.id, version: first, place, only_there: only })
      if (!found || asked !== place + onlyThere) return
      painter?.place(await loaded(found.share))
    }
    turned()
  }

  const key = h('button', { type: 'button', class: 'key', onclick: keep }, h('span', {}, say('grade.keep')))
  async function keep() {
    const sheet = desk.sheet
    key.disabled = true
    if (rests(said) && !cube) { close(); await putOnTop(first); return away() }
    // only what is different from what lies there is the person's own
    const lies = standsOn(top(), card.id), now = { ...said, cube: cube?.name ?? '', ...cube && { cube_amount: amount }, ...model.id === 'picture' && { place, ...place && { only_there: onlyThere } } }
    const changed = Object.fromEntries(Object.entries(now).filter(([name, value]) => value !== (lies[name] ?? RESTS[name] ?? 0)))
    if (await sendOrKeep('draw', { idea: sheet.title, card: card.id, sheet: sheet.id, settings: { picture: first, ...changed } }, true)) return close()
    key.disabled = false
  }

  function close() {
    closed = true
    painter?.close()
    thumbs?.painter.close()
    if (source instanceof HTMLVideoElement) source.pause()
  }

  /** The clip runs under the canvas. What lies left of the line is the clip itself. */
  function film(its) {
    const video = h('video', { class: 'old', src: address(filmOf(its).file), loop: true, muted: true, playsinline: true, preload: 'auto' })
    const play = h('button', { type: 'button', class: 'act', onclick: () => video.paused ? video.play() : video.pause() })
    const sign = () => play.replaceChildren(icon(video.paused ? 'play' : 'pause'), h('span', {}, say(video.paused ? 'clip.play' : 'clip.pause')))
    video.onplay = video.onpause = sign
    sign()
    stageActs.prepend(play)
    const next = () => { if (closed) return; painter?.picture(video); tick(); video.requestVideoFrameCallback?.(next) ?? requestAnimationFrame(next) }
    return new Promise((ready, broken) => {
      video.onerror = broken
      video.onloadeddata = () => { ready(video); next(); if (!still.matches) video.play().catch(() => {}) }
    })
  }

  async function begin() {
    known = await must('take_colours', { sheet: desk.sheet.id, version: version.id })
    if (!known || !desk.sheet) return away()
    first = known.version
    reason.textContent = known.why ? [known.by, known.why].filter(Boolean).join(say('knobs.colon')) : ''
    reason.hidden = !known.why
    const its = desk.sheet.versions.find(({ id }) => id === first), at = nameOf(desk.sheet.id, first)
    const old = filmOf(its) ? await film(its).catch(() => null) : Object.assign(await loaded(pictureAt(at, its.picture, width)), { className: 'old', alt: '', draggable: false })
    if (!old) return away()
    source = old
    const [wide, high] = [old.videoWidth || old.naturalWidth, old.videoHeight || old.naturalHeight], scale = SMALL / Math.max(wide, high)
    Object.assign(canvas, { width: wide, height: high })
    const grip = line(view)
    try {
      painter = new Graded(canvas)
      painter.picture(old)
      view.replaceChildren(canvas, old, grip)
    } catch {
      painter = null
      view.replaceChildren(Object.assign(old, { className: '' }))
      lastRow.prepend(h('p', { class: 'line quiet' }, say('grade.blind')))
    }
    try {
      const small = Object.assign(document.createElement('canvas'), { width: Math.round(wide * scale), height: Math.round(high * scale) }), one = Object.assign(document.createElement('canvas'), { width: small.width, height: small.height })
      small.getContext('2d').drawImage(old, 0, 0, small.width, small.height)
      thumbs = { painter: new Graded(one), canvas: one, width: small.width, height: small.height }
      thumbs.painter.picture(small)
    } catch { thumbs = null }
    beside.style.setProperty('--shape', Math.min(Math.max(wide / high, .8), 1.5))
    const had = work.had ?? { said: known.graded ? known.said : known.tidy, place: known.place, onlyThere: known.only_there, cube: known.cube, amount: known.cube_amount }
    lent = had.lent ?? null
    mine = picked = Boolean(work.had)
    put(had.said, had.start)
    lie()
    if (had.cube) layTable(await must('show_cube', { cube: had.cube }), had.amount)
    if (had.place) { place = had.place; await where(had.onlyThere) }
    ready = true
    if (painter && !still.matches) requestAnimationFrame(() => { view.classList.add('runs'); setTimeout(() => view.classList.remove('runs'), 2200) })
    showDesk()
  }

  lastRow.append(more, key)
  beside.append(reason, row, h('div', { class: 'by-hand' }, h('div', { class: 'numbers-of' }, rulers.map(({ element }) => element)), h('div', { class: 'three' }, strip.element, h('div', { class: 'discs' }, wheels.elements))), lastRow, file)
  new ResizeObserver(() => painter && strip.show(canvas)).observe(strip.element)
  begin()
  return { beside, picture: h('div', { class: 'parts' }, filmOf(version) && h('div', { class: 'head' }, stageActs), view), leave: () => { close(); away() } }
}

async function loaded(src) {
  const image = new Image()
  image.src = src
  await image.decode()
  return image
}
