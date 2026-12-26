import { h } from '../dom.js'
import { say, spoken, told } from '../server.js'
import { act } from '../sign.js'
import { act as ask, stop } from '../actions.js'
import { desk, isGoing, nameOf, pictureAt, show } from '../state.js'
import { troubled } from '../table.js'
import { icon } from '../icons.js'
import { languageOf } from '/underlight/fonts/speaks.js'
import { again, enlarge, larger, vary } from '../batch/going_on.js'
import { isBatch, wasSeen } from '../brothers.js'
import { ahead } from '../batch/large.js'
import { batchOf } from '../batch/values.js'
import { HERE } from '../english.js'
import { openFrom } from './opening.js'
import { onItsWay } from '../asking/shows.js'
import { stage } from '../asking/asking.js'
import { asTheySaid } from './asked.js'

/** A print narrower than this has no room for words. */
const SLIGHT = 96, STEP = 160, LINGERS = 90, TAPES = 3
const still = matchMedia('(prefers-reduced-motion: reduce)')
const nameOfIt = its => nameOf(its.sheet, its.version)
const cardOf = its => desk.cards.find(({ id }) => id === its.card)

/** A picture that was made in one piece has one place, also while it is still to come. Of a press that was stopped only what was drawn stays, and each keeps its number when others were put away. */
function placesOf(its) {
  const all = its.pieces.length ? its.pieces : Array.from({ length: isGoing(its) && its.batch?.count || 1 }, () => ({ file: its.picture, kind: 'picture', facts: {}, width: its.width || its.settings.width, height: its.height || its.settings.height }))
  const drawn = all.findLastIndex(piece => piece.file) + 1
  return all.slice(0, its.pieces.length && drawn && !isGoing(its) ? drawn : all.length).map((piece, place) => ({ ...piece, number: place + 1 })).filter(piece => !piece.away)
}
export const countOf = its => placesOf(its).length
/** Whether words stand in the place of the picture: who writes its prompt, or why it was not drawn. */
export const tells = its => Boolean(its.asked || its.trouble && !its.pieces.some(piece => piece.file))
const fileOf = (its, piece) => piece.kind === 'picture' ? piece.file : piece.file && its.picture
const addressOf = (its, piece, number, width) => `${pictureAt(nameOfIt(its), fileOf(its, piece), width)}${its.pieces.length > 1 && piece.kind === 'picture' ? `&number=${number}` : ''}`

/** The same press always has the same piece of tape. */
const tapeOf = its => 1 + [...nameOfIt(its)].reduce((sum, letter) => sum + letter.charCodeAt(0), 0) % TAPES

/** One press: a print with its pictures, and its words on the lower edge. The element stays as long as the press lies in the feed. */
export function group(first) {
  let its = first, lines = null, near = false, isFirst = false
  const cells = new Map(), note = h('div', { class: 'its-note' }), grid = h('div', { class: 'cells', role: 'group', onkeydown: walk }, note), words = h('div', { class: 'its-words' })
  const element = h('article', { class: 'press', 'data-tape': tapeOf(first) }, grid, words)
  element.its = () => its

  function cell(number) {
    const acts = h('div', { class: 'acts' }), film = h('span', { class: 'grain' })
    const comes = () => ahead(nameOfIt(its), fileOf(its, its.pieces[number - 1] ?? {}), number, its.pieces.length)
    let soon = 0
    const frame = h('button', { type: 'button', class: 'shot', 'aria-label': say('batch.which', { number }), onclick: () => openFrom(its, number, pictureIn(number)), onpointerdown: comes,
      onpointerenter: event => { if (event.pointerType === 'mouse') soon = setTimeout(comes, LINGERS) }, onpointerleave: () => clearTimeout(soon) }, film)
    const run = h('div', { class: 'run', 'data-pen': 'run', hidden: true }), count = h('b')
    return { number, frame, film, acts, run, count, figure: h('figure', {}, frame, h('figcaption', {}, count, acts, run)), file: '', wide: 0 }
  }

  const asWide = one => lines && Math.min(1280, Math.ceil(one.size * devicePixelRatio / STEP) * STEP)

  /** What is being changed lies there until the new one comes. */
  function beneath(one) {
    const wanted = asWide(one)
    if (wanted && near && !one.film.firstChild) one.film.replaceChildren(h('img', { class: 'before', alt: '', src: pictureAt(`${its.sheet}/${its.changes.version}`, its.changes.file, wanted) }))
  }

  /** The browser keeps what it shows until it has the picture itself. */
  function light(one, piece) {
    const file = fileOf(its, piece), wanted = asWide(one)
    if (!file || !wanted || !near || one.file === file && one.wide >= wanted) return
    const fresh = one.file !== file, had = Boolean(one.file)
    Object.assign(one, { file, wide: wanted })
    const picture = h('img', { alt: '', draggable: 'false', src: addressOf(its, piece, one.number, wanted) })
    picture.decode().catch(() => {}).then(() => {
      if (one.file !== file || one.wide !== wanted) return
      one.film.replaceChildren(picture)
      wasSeen(nameOfIt(its), one.number, picture.src)
      if (fresh && !had && !still.matches && isGoing(its)) picture.animate([{ opacity: .3 }, { opacity: 1 }], 320)
    })
  }

  const pictureIn = number => cells.get(number)?.film.querySelector('img:not(.early, .before)') ?? null

  function develop() {
    const places = placesOf(its), going = isGoing(its), now = desk.progress[nameOfIt(its)], many = places.length > 1
    const at = going ? now?.place || places.find(piece => !piece.file)?.number : 0
    for (const piece of places) {
      if (!cells.has(piece.number)) cells.set(piece.number, cell(piece.number))
      const one = cells.get(piece.number), file = fileOf(its, piece), ratio = tells(its) && lines ? lines.ratio : piece.width && piece.height ? piece.width / piece.height : (its.settings.width || 1) / (its.settings.height || 1)
      const isGrowing = going && (!file && one.number === at || Boolean(piece.facts.unfinished))
      one.count.textContent = many ? String(one.number) : ''
      one.size = lines?.size
      one.figure.style.setProperty('--ratio', ratio)
      one.frame.disabled = !file
      one.frame.classList.toggle('empty', !file)
      one.run.hidden = !isGrowing
      if (isGrowing) {
        one.run.style.setProperty('--share', many ? now?.ofPlace ?? 0 : now?.share ?? 0)
        if (its.changes) beneath(one)
        else if (now?.preview && one.preview !== now.preview) early(one, now.preview)
      }
      light(one, piece)
      const isLiked = its.liked.includes(one.number), key = [file, isLiked, spoken(), going, Boolean(larger())].join()
      if (one.key !== key) { one.key = key; one.acts.replaceChildren(...file ? actsOf(one, piece, isLiked) : []) }
      one.figure.classList.toggle('liked', isLiked)
    }
    for (const [number, { figure }] of cells) if (!places.some(piece => piece.number === number)) { figure.remove(); cells.delete(number) }
    for (const [place, { number }] of places.entries()) if (grid.children[place] !== cells.get(number).figure) grid.insertBefore(cells.get(number).figure, grid.children[place] ?? null)
  }

  function early(one, preview) {
    one.preview = preview
    const picture = new Image()
    Object.assign(picture, { className: 'early', alt: '' })
    picture.onload = () => { if (!one.file) one.film.replaceChildren(picture) }
    picture.src = `/underlight/preview/${its.sheet}?number=${preview}`
  }

  const actsOf = (one, piece, isLiked) => [
    isBatch(its) && act('pictures', say('batch.vary'), { onclick: () => vary(its, one.number, 'slight') }),
    piece.kind === 'picture' && larger() && act('larger', say('batch.enlarge'), { onclick: () => enlarge(its, one.number) }),
    act('save', say('batch.save'), { href: `${pictureAt(nameOfIt(its), piece.file)}${its.pieces.length > 1 ? `&number=${one.number}` : ''}`, download: piece.file.split('/').at(-1) }),
    h('button', { type: 'button', class: 'act heart', 'aria-pressed': String(isLiked), 'aria-label': say('feed.like'), title: say('feed.like'), onclick: () => like(one.number, !isLiked) }, icon('heart'))
  ].filter(Boolean)

  async function like(number, on) {
    const done = await ask('like', { sheet: its.sheet, version: its.version, number, on })
    if (done) { its = { ...its, liked: done.liked }; develop() }
  }

  /** The sentence and what was set go back onto the slip. */
  function reuse() {
    const card = cardOf(its)
    Object.assign(desk, { ...card && { card }, words: its.idea, prompt: null, model: its.choice === card?.model ? '' : its.choice, unsent: true, writing: true })
    desk.like = its.prompt && its.written_by && its.written_by !== HERE ? { name: nameOfIt(its), words: its.idea, prompt: its.prompt, who: its.written_by, choice: its.choice } : null
    const batch = batchOf()
    desk.touched = { ...its.by_hand, ...Object.fromEntries(Object.entries(its.batch).filter(([name, value]) => batch?.[name] && value !== batch[name].tested)) }
    show()
  }

  function speak() {
    if (its.asked) return speakOfAsk()
    const going = isGoing(its), files = placesOf(its).filter(piece => piece.file)
    const key = JSON.stringify([its.state, its.idea, files.length, spoken(), tells(its), desk.closed])
    if (words.dataset.key === key) return
    words.dataset.key = key
    const card = cardOf(its)
    words.replaceChildren(...[
      h('button', { type: 'button', class: 'sentence', lang: languageOf(its.idea), title: its.idea || its.title, disabled: !files.length, onclick: () => openFrom(its, files[0].number, pictureIn(files[0].number)) }, its.idea || its.title),
      h('div', { class: 'acts' }, going ? act('close', say('desk.stop'), { title: say('desk.stop'), onclick: () => stop(its.sheet) }) : [
        card && again(its) && act('again', say(its.pieces.length > 1 ? 'feed.again' : 'feed.again.one'), { title: say(its.pieces.length > 1 ? 'feed.again' : 'feed.again.one'), onclick: again(its) }),
        act('back', say('feed.reuse'), { title: say('feed.reuse'), onclick: reuse }),
        files.length > 1 && act('save', say('batch.save_all'), { title: say('batch.save_all'), onclick: saveAll })])
    ])
    note.replaceChildren(...tells(its) ? troubled(told(its.trouble)).filter(Boolean) : [])
  }

  /** Still without words: the sentence, and who writes. A place for a pasted answer stays as it is while somebody uses it. */
  function speakOfAsk() {
    const key = JSON.stringify([its.asked.id, its.idea, stage(its.asked), spoken()])
    if (words.dataset.key === key || note.contains(document.activeElement) && document.activeElement.value) return
    words.dataset.key = key
    words.replaceChildren(h('div', { class: 'sentence', lang: languageOf(its.idea) }, its.idea))
    note.replaceChildren(...onItsWay(its.asked, asTheySaid(its.asked)).filter(Boolean))
  }

  /** The browser takes one file after the other. */
  async function saveAll() {
    for (const link of grid.querySelectorAll('a[download]')) {
      link.click()
      await new Promise(done => setTimeout(done, 250))
    }
  }

  function walk(event) {
    const frames = [...grid.querySelectorAll('.shot')], at = frames.indexOf(document.activeElement), step = { ArrowRight: 1, ArrowLeft: -1, ArrowDown: lines.across, ArrowUp: -lines.across }[event.key]
    if (at < 0 || !step || !frames[at + step]) return
    event.preventDefault()
    event.stopPropagation()
    frames[at + step].focus()
  }

  return {
    element,
    pictureIn,
    get its() { return its },
    /** `news` is what is known of the press now, `arrangement` how all of them lie. */
    show(news = its, arrangement = lines, first = isFirst) {
      its = news
      lines = arrangement
      isFirst = first
      element.classList.toggle('lit', first)
      element.classList.toggle('arriving', isGoing(its))
      element.classList.toggle('tells', tells(its))
      if (lines) {
        element.style.setProperty('--its-wide', `${lines.width}px`)
        element.style.marginInlineEnd = lines.left ? `${lines.left}px` : ''
        element.classList.toggle('slight', lines.width < SLIGHT)
        element.classList.toggle('single', placesOf(its).length === 1)
        grid.style.cssText = `--columns:${lines.across};--wide:${lines.size}px`
      }
      develop()
      speak()
    },
    /** Where and how large it lies. */
    lie(arrangement) { if (JSON.stringify(arrangement) !== JSON.stringify(lines)) this.show(its, arrangement) },
    /** Its files are asked for once it comes near the window. */
    comes(now) { if (near !== now) { near = now; if (near) develop() } },
    /** What it takes up before it was ever laid out, so that nothing jumps when it is. */
    high: () => lines.high
  }
}
