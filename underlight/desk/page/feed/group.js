import { h } from '../dom.js'
import { say, spoken, told } from '../server.js'
import { act } from '../sign.js'
import { act as ask, stop } from '../actions.js'
import { desk, isGoing, nameOf, pictureAt, show } from '../state.js'
import { troubled } from '../table.js'
import { icon } from '../icons.js'
import { languageOf } from '/underlight/fonts/speaks.js'
import { again, enlarge, larger, vary } from '../batch/going_on.js'
import { isBatch, readOther, wasSeen } from '../brothers.js'
import { ahead } from '../batch/large.js'
import { HERE } from '../english.js'
import { sent } from '../at_feed.js'
import { openFrom } from './opening.js'
import { handWords } from './set.js'
import { onItsWay, aiAct } from '../asking/shows.js'
import { near as nearAi, stage } from '../asking/asking.js'
import { rewrite, asTheySaid } from './asked.js'
import { APART, GAP, highOf, MARGIN, PAD, SPREAD, WORDS, widthOf } from './grid.js'

const STEP = 160, LINGERS = 90, FOUR = 4, SPEAKS = 250, TAKEN = 196, LINE = 23, ROOM = { zh: 208, ko: 214, ja: 262, en: 252 }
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
const fileOf = (its, piece) => piece.kind === 'picture' ? piece.file : piece.file && its.picture
const addressOf = (its, piece, number, width) => `${pictureAt(nameOfIt(its), fileOf(its, piece), width)}${its.pieces.length > 1 && piece.kind === 'picture' ? `&number=${number}` : ''}`

const timeOf = its => {
  const at = new Date(its.made_at), today = at.toDateString() === new Date().toDateString()
  return new Intl.DateTimeFormat(spoken(), today ? { hour: '2-digit', minute: '2-digit', hour12: false } : { month: 'short', day: 'numeric' }).format(at)
}

const halfOf = lines => lines && (lines.size - (lines.gap ?? GAP)) / 2
const pressOf = lines => widthOf(lines) + 2 * (lines.pad ?? PAD)

/** One press: its pictures on the lines all of them share, and its words with them. The element stays as long as the press lies in the feed. */
export function group(first) {
  let its = first, lines = null, near = false, isFirst = false
  const cells = new Map(), grid = h('div', { class: 'cells', role: 'group', onkeydown: walk }), words = h('div', { class: 'its-words' })
  const element = h('article', { class: 'press' }, h('div', { class: 'lies' }, h('div', { class: 'paper' }), grid), words)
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

  const isShort = () => Boolean(lines?.cols) && !lines.alone && pressOf(lines) < SPREAD.short, isBare = () => isShort() && placesOf(its).length === 1
  const pictureIn = number => cells.get(number)?.film.querySelector('img:not(.early, .before)') ?? null

  function develop() {
    const places = placesOf(its), going = isGoing(its), now = desk.progress[nameOfIt(its)], many = places.length > 1
    const at = going ? now?.place || places.find(piece => !piece.file)?.number : 0
    for (const piece of places) {
      if (!cells.has(piece.number)) cells.set(piece.number, cell(piece.number))
      const one = cells.get(piece.number), file = fileOf(its, piece), ratio = piece.width && piece.height ? piece.width / piece.height : (its.settings.width || 1) / (its.settings.height || 1)
      const isGrowing = going && (!file && one.number === at || Boolean(piece.facts.unfinished))
      one.count.textContent = many ? String(one.number) : ''
      one.size = places.length > FOUR ? halfOf(lines) : lines?.size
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
    sent('')
    Object.assign(desk, { ...card && { card }, words: its.idea, touched: { ...its.by_hand }, model: its.choice === card?.model ? '' : its.choice, unsent: true, writing: true })
    show()
  }

  function speak() {
    if (its.asked) return speakOfAsk()
    const going = isGoing(its), read = its.written_by && its.prompt !== its.idea || readOther(its) ? its.prompt : '', failed = its.trouble && !its.pieces.some(piece => piece.file)
    const key = JSON.stringify([its.state, its.idea, read, its.by_hand, its.seconds, isFirst, spoken(), Boolean(failed), desk.closed, nearAi()])
    if (words.dataset.key === key) return
    words.dataset.key = key
    const card = cardOf(its), set = handWords({ ...its.by_hand, ...its.batch?.quality && its.batch.quality !== 'standard' && { quality: its.batch.quality } }, { card: its.card })
    const choice = card?.models.find(({ id }) => id === its.choice), facts = [card && card.id !== 'text_to_picture' && card.name, choice?.called, ...set.map(({ words }) => words)].filter(Boolean)
    const when = going ? '' : its.seconds && isFirst ? say('batch.took', { count: its.seconds < 10 ? Math.round(its.seconds * 10) / 10 : Math.round(its.seconds) }) : timeOf(its), files = placesOf(its).filter(piece => piece.file).length
    const unfold = () => { words.classList.toggle('unfolded') }
    words.replaceChildren(...[
      h('button', { type: 'button', class: 'sentence', lang: languageOf(its.idea), onclick: unfold }, its.idea || its.title),
      failed && h('div', { class: 'note' }, ...troubled(told(its.trouble)).filter(Boolean)),
      h('p', { class: 'by' }, h('span', {}, read ? its.written_by === HERE ? say('words.here') : its.written_by ? say('feed.by', { who: its.written_by }) : say('feed.prompt') : ''), h('span', {}, when), !going && read && aiAct('again', 'imagine', () => rewrite(its), () => desk.looksUp())),
      read && h('button', { type: 'button', class: 'read', lang: 'en', onclick: unfold }, read),
      h('p', { class: 'known' }, ...facts.map(fact => h('span', {}, fact))),
      h('div', { class: 'acts' }, going ? act('close', say('desk.stop'), { onclick: () => stop(its.sheet) }) : [
        card && again(its) && act('again', say(its.pieces.length > 1 ? 'feed.again' : 'feed.again.one'), { title: say(its.pieces.length > 1 ? 'feed.again' : 'feed.again.one'), onclick: again(its) }),
        act('back', say('feed.reuse'), { title: say('feed.reuse'), onclick: reuse }),
        files > 1 && act('save', say('batch.save_all'), { title: say('batch.save_all'), onclick: saveAll })])
    ].filter(Boolean))
  }

  /** Still without words: the sentence, and who writes. A place for a pasted answer stays as it is while somebody uses it. */
  function speakOfAsk() {
    const key = JSON.stringify([its.asked.id, its.idea, stage(its.asked), spoken()])
    if (words.dataset.key === key || words.contains(document.activeElement) && document.activeElement.value) return
    words.dataset.key = key
    words.replaceChildren(...[h('div', { class: 'sentence', lang: languageOf(its.idea) }, its.idea), ...onItsWay(its.asked, asTheySaid(its.asked))].filter(Boolean))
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
      if (lines) {
        const small = placesOf(its).length > FOUR, press = pressOf(lines)
        element.dataset.words = lines.words
        element.style.setProperty('--press', `${press}px`)
        const own = { ...lines, across: Math.min(lines.across, placesOf(its).length) }
        element.style.setProperty('--paper-wide', `${pressOf(own)}px`)
        element.style.gridColumn = lines.cols ? `span ${lines.across}` : ''
        element.classList.toggle('spread', Boolean(lines.cols))
        element.classList.toggle('signs', Boolean(lines.cols) && press < SPREAD.signs)
        element.classList.toggle('alone', Boolean(lines.alone))
        element.classList.toggle('short', isShort())
        element.classList.toggle('bare', isBare())
        element.classList.toggle('twice', !lines.cols && highOf(lines.words, press) === WORDS.twice)
        element.classList.toggle('few', lines.words === 'beside' && this.high() < SPEAKS)
        element.style.setProperty('--reads', Math.max(1, Math.min(isFirst ? 12 : 5, Math.floor((this.high() - TAKEN) / LINE))))
        grid.style.cssText = `--columns:${small ? lines.across * 2 : lines.across};--wide:${small ? halfOf(lines) : lines.size}px;column-gap:${lines.gap ?? GAP}px`
        grid.classList.toggle('narrow', (small ? lines.size / 2 : lines.size) < (ROOM[spoken().slice(0, 2)] ?? ROOM.en))
      }
      develop()
      speak()
    },
    /** Its files are asked for once it comes near the window. */
    comes(now) { if (near !== now) { near = now; if (near) develop() } },
    /** What it takes up before it was ever laid out, so that nothing jumps when it is. */
    high() {
      const places = placesOf(its), small = places.length > FOUR, across = small ? lines.across * 2 : lines.across, wide = small ? halfOf(lines) : lines.size, { width, height } = places[0]
      return Math.round(Math.ceil(places.length / across) * (wide * (height || 1) / (width || 1) + (isBare() ? 0 : MARGIN)) + (lines.pad ?? PAD) + (lines.cols ? lines.alone ? 0 : isShort() ? WORDS.two : WORDS.below : highOf(lines.words, pressOf(lines))))
    }
  }
}

/** The most one press takes with its words. */
export const widthOfPress = lines => pressOf(lines) + (lines.words === 'beside' ? APART + WORDS.most : 0)
