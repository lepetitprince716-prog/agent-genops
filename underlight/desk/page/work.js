import { $, composes, fill, h } from './dom.js'
import { known, say, size, spoken } from './server.js'
import { desk, canServe, drawnFromWords, filmOf, hears, isBroken, isGoing, isWall, mayRepeat, model, mover, onlyWords, show, top, turnedSince, view, wordsFor } from './state.js'
import { turn } from './live.js'
import { again, answered, changer, choose, copyLetter, draw, drawNew, drawWith, fetchFirst, forget, goOn, lift, redraw, reply, sendOrKeep, stop, wanted } from './actions.js'
import { openDrawer } from './drawer.js'
import { undrawnValues } from './controls.js'
import { drawsWith, drawsWithActs } from './wearing.js'
import { about, layRows, place as setPlace } from './batch/rows.js'
import { strip } from './batch/one.js'
import { change } from './batch/going_on.js'
import { countNow, qualityNow } from './batch/values.js'
import { laysOut } from './batch/layout.js'
import { isBatch, openedIn, picturesOf, promptOf, readOther } from './brothers.js'
import { atFeed, isSaid, lastSaid, likeNow } from './at_feed.js'
import { newest } from './feed/feed.js'
import { fitLine, line, lineKey } from './feed/dock.js'
import { fox } from './feed/fox.js'
import { glass, showMenus } from './menus/menus.js'
import { aiAct } from './asking/shows.js'
import { near } from './asking/asking.js'
import { toFeed } from './feed/opening.js'
import { isTurned, presets, set, takeBack, wordOf } from './dials.js'
import { door, rulers, wordsAs } from './rulers.js'
import { choosePicture } from './colours/drop.js'
import { cost, offer, openEnvelope, pair } from './envelopes.js'
import { accept, canLie, cardOf, comesFirst, held, liesBeside, linesCard, nameOfTool, putDown, take, takes, waitsForModel, writes } from './taking.js'
import { toolOn } from './hand.js'
import { besideSlip, leave } from './table.js'
import { act } from './sign.js'
import { giveAct } from './given.js'
import { choice, heading, written } from './tool/tool.js'
import { named } from './names.js'
import { chooseWay, chosenWay, isTraced, linesRulers, turnedFor, wayFor } from './tracing.js'
import { choicesOf, elsewhere, pick, pickedFor } from './moved/moved.js'
import { called, castOf, drawsAgain, inIt, settingsOf } from './cast/cast.js'
import { solidOf } from './turntable/mount.js'
import { best } from './wish.js'
import { others, question } from './guest.js'
import { hasNodes, isOwn, paperNote } from './own.js'
import { lackAct, lackKey, lacking, lackRow } from './lack.js'
import { samples } from './strokes/samples.js'
import { howMany, takenDraft, wallPress } from './wall/wall.js'
import { large } from './wall/large.js'
import { wallNote } from './wall/note.js'
import { forNextWall } from './wall/rating.js'
import { isYours, outside } from './outside.js'
import { pictures } from './pictures_for_ai.js'
import { from as whose, HERE, isUnread, notedKey, rating, under } from './english.js'
import { letters } from './unwritten.js'
import { languageOf, reading } from '/underlight/fonts/speaks.js'

const form = $('work')

/** A slip to write on. An empty one shows where to begin; the first one of an empty desk is yellow even so. */
function slip(id, field, go, change) {
  const text = h('textarea', { id, name: field, rows: 1, oninput: event => { desk[field] = event.target.value; change?.(); show() }, onkeydown: event => {
    if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); go() }
  } })
  // what was sent already is marked as a whole; a second press sets the cursor
  let whole = false
  text.addEventListener('focus', () => { whole = field === 'words' && atFeed() && isSaid(); if (whole) text.select() })
  text.addEventListener('click', () => { if (whole && text.selectionStart === text.selectionEnd) text.select(); whole = false })
  const read = reading(text), place = h('div', { onclick: () => text.focus() }, text, read.element)
  return { place, text, show(words, about, kind) {
    if (text.value !== words) text.value = words
    if (text.placeholder !== about) text.placeholder = about
    text.setAttribute('aria-label', about.split('\n')[0])
    place.className = `${kind} ${words ? '' : 'empty'}`
    read.show()
    fit(text)
    text.classList.toggle('scrolls', text.scrollHeight > text.clientHeight + 8)
  } }
}

/** Firefox has no `field-sizing`. */
function fit(text) {
  if (CSS.supports('field-sizing', 'content')) return
  text.style.height = 'auto'
  text.style.height = `${text.scrollHeight}px`
}

/** The page of the book ends between two lines, however low its sheet is. */
function wholeLines() {
  prompt.style.removeProperty('--fits')
  const line = parseFloat(getComputedStyle(prompt).lineHeight)
  prompt.style.setProperty('--fits', Math.max(1, Math.floor((prompt.clientHeight + 1) / line)))
  for (const [name, high] of [['--book-line', line], ['--rest-wide', all?.offsetWidth ?? 0]]) body.style.setProperty(name, `${high}px`)
}
/** Beside a picture that lies there large, what the AI thought out gives up a line or two before anything runs over its edge. True when some of it is not to be seen. */
function giveWay() {
  body.style.removeProperty('--says')
  const thought = document.body.classList.contains('batch') && !desk.reads && body.querySelector('.added'), over = thought ? body.scrollHeight - body.clientHeight : 0
  if (over > 0) body.style.setProperty('--says', Math.max(1, Math.floor((thought.clientHeight - over + 1) / parseFloat(getComputedStyle(thought).lineHeight))))
  return over > 0
}
const whenRoomChanges = new ResizeObserver(() => { if (body.hidden) return; const gave = giveWay(); if (prompt.classList.contains('longer')) wholeLines(); else if (gave && all) all.hidden = false })
for (const one of [form, ...form.children]) whenRoomChanges.observe(one)

/** Arrow up in the empty slip brings the last sentence back. */
form.addEventListener('keydown', event => {
  if (event.key !== 'ArrowUp' || event.target.id !== 'words' || event.target.value || !atFeed()) return
  const words = lastSaid(newest()?.idea)
  if (!words) return
  event.preventDefault()
  Object.assign(desk, { words, unsent: true })
  show()
  event.target.setSelectionRange(words.length, words.length)
})
const idea = slip('words', 'words', enter, () => { desk.unsent = true; if (desk.words.trim()) turn({ idea: desk.words }) })
const next = slip('next', 'next', enter)
const head = h('div', { class: 'top' }), body = h('div', { class: 'told' }), signPlace = h('div', { class: 'contents' }), rows = h('div', { class: 'rows' }, rulers), offerPlace = h('div', { class: 'contents' }), lackPlace = h('div', { class: 'contents' }), paperPlace = h('div', { class: 'contents' }), wallPlace = h('div', { class: 'contents' }), beyond = h('div', { class: 'beyond' }), before = h('div', { class: 'before' }), hands = h('div', { class: 'contents' }), say_ = h('div', { class: 'say' }), anewPlace = h('div', { class: 'anew' }), foot = h('div', { class: 'foot' }), ways = h('div', { class: 'ways' })
const givePlace = h('div', { class: 'giving' }), stripPlace = h('div', { class: 'contents' })
$('notes').after(stripPlace, head, idea.place, givePlace, before, hands, body, signPlace, setPlace, beyond, rows, wallPlace, paperPlace, offerPlace, lackPlace, say_, anewPlace, foot, ways)
const begin = () => { const { go, off } = press(); if (!off) go?.() }
form.onsubmit = event => { event.preventDefault(); begin() }

const isDrawing = () => isGoing(top())

/** A card that fits the words better, once the hand has rested for a moment. It is only ever offered. */
const PAUSE = 300
let read = '', found = null, soon
const said = () => (top() ? desk.next : desk.words).trim()
function offered(at_once) {
  const words = said()
  if (!words || words === desk.refused.trim() || isDrawing() || question() || !top() && desk.card.page) return null
  if (words !== read && at_once) look(words)
  else if (words !== read) { clearTimeout(soon); soon = setTimeout(() => { look(said()); show() }, PAUSE) }
  return found
}
function look(words) {
  read = words
  const inHand = top() ? mover(top()) ?? changer() : desk.card, card = words ? best(words, desk.cards.filter(other => other.id === 'own' ? !isOwn(top()) : top()?.picture || !takes(other, 'solid'))) : null
  // without a picture there is nothing to change, however much the words sound like it
  found = card && canServe(card, top()) && card !== inHand && card !== called() && !(onlyWords(card) && !top()) ? card : null
}


/** The one button. It says what happens. */
function press() {
  const version = top(), begun = drawnFromWords(version), card = held(), asked = question()
  if (desk.bringing || !desk.card) return {}
  if (asked && !card) return { says: say('desk.tell'), go: () => reply(asked, { words: desk.next.trim() }), off: !desk.next.trim() }
  if (card && isWall(version)) return takenDraft() ? { says: say('card.draft_wall.large'), go: () => large(version, takenDraft()) } : { says: say('card.draft_wall.first'), off: true }
  if (card) {
    if (!canBegin(card)) {
      const doing = comesFirst(card)
      return doing ? { says: doing.name, go: () => take(doing.id) } : { says: say('desk.blank.pick'), go: choosePicture }
    }
    if (canLie(card)) return { says: card.name, go: () => take(card.id) }
    const doing = comesFirst(card) ?? card, lack = lacking(kindOf(doing))
    const does = doing === card && card.gives !== 'model' && !waitsForModel(card) ? say('desk.draw') : doing.name
    if (lack) return { says: does, first: getting(lack), go: () => fetchFirst(lack.model, !waitsForModel(doing) && forCard(doing)), off: writes(doing) && !desk.next.trim() }
    return { says: does, go: () => drawWith(doing, byHand(doing)), off: writes(doing) && !desk.next.trim() }
  }
  const theirs = !desk.next.trim() && outside()?.press()
  if (theirs) return theirs
  if (isYours(version)) return {}
  if (laysOut() || atFeed()) return batchPress(version)
  const lack = version ? null : lacking(called() ? kindOf(called()) : desk.card.models.find(one => one.id === model()))
  if (!version) {
    const free = !desk.words.trim() && known(`card.${desk.card.id}.anything`) ? say(`card.${desk.card.id}.anything`) : '', given = { ...wanted(), ...free && { idea: free, anything: true } }
    return { says: free || say('desk.draw'), first: lack && getting(lack), go: () => lack ? fetchFirst(lack.model, given) : free ? sendOrKeep('draw', given) : draw(), off: !given.idea }
  }
  if (isDrawing()) return { says: say('desk.stop'), go: () => stop(desk.sheet.id) }
  const wall = isWall(version) && wallPress()
  if (wall?.go) return wall
  const ahead = desk.next.trim() && !mover(version) && changer() && lacking(kindOf(changer()))
  if (ahead) return { says: say('desk.change_it'), first: getting(ahead), go: () => fetchFirst(ahead.model, forCard(changer())) }
  if (desk.next.trim() && filmOf(version)) return { says: say('clip.again'), go: goOn }
  if (desk.next.trim()) return changer() ? { says: say('desk.change_it'), go: goOn } : begun ? { says: wall?.says ?? say('desk.redraw_all'), go: goOn } : { go: () => openEnvelope('change') }
  if (desk.unsent && begun) return { says: say(isTurned() ? 'desk.draw_like_this' : 'desk.redraw_all'), go: draw, off: !desk.words.trim() || desk.prompt?.trim() === '' }
  if (mayRepeat(version) && !wall?.again) return { says: say('desk.redraw'), go: redraw }
  return (wall?.again || version.state === 'done') && 'seed' in version.settings && desk.cards.some(({ id }) => id === version.card) ? { says: wall?.says ?? say(filmOf(version) ? 'clip.again' : solidOf(version) ? 'solid.again' : 'desk.again'), go: again } : {}
}

/** On the slip over the feed the button makes new ones with what stands in the rows. Under one picture that lies there large it changes that one, and needs words. */
function batchPress(version) {
  const words = desk.next.trim(), number = openedIn(version)
  if (version) {
    const card = changer(), kind = card && kindOf(card), lack = card && lacking(kind)
    return { says: say('batch.change'), first: lack ? getting(lack) : '', time: about(kind?.seconds), go: () => lack ? fetchFirst(lack.model, { ...forCard(card), ...picturesOf(version).length > 1 && { number } }) : change(version, number, card, words), off: !words || !card }
  }
  const lack = lacking(desk.card.models.find(one => one.id === model())), quality = qualityNow(), count = countNow()
  const free = !desk.words.trim() && known(`card.${desk.card.id}.anything`) ? say(`card.${desk.card.id}.anything`) : '', given = { ...wanted(), ...free && { idea: free, anything: true } }

  return {
    says: free || (count > 1 ? say('batch.make', { count }) : say('batch.make.one')), first: lack ? getting(lack) : quality?.fetch ? say('desk.get_first', { size: quality.fetch.size }) : '', time: about(quality ? quality.seconds : door.knobs()?.takes?.seconds),
    go: () => lack ? fetchFirst(lack.model, given) : quality?.fetch ? fetchFirst(quality.fetch.model, given) : free ? sendOrKeep('draw', given) : draw(), off: !given.idea
  }
}

const kindOf = card => card.models.find(one => one.id === desk.kind) ?? card.models.find(one => one.id === card.model)
/** Files that lie elsewhere on this computer need no download, so nobody has to hear of them. */
const getting = lack => lack.bytes ? say('desk.get_first', { size: size(lack.bytes) }) : ''
const byHand = card => ({ idea: writes(card) ? desk.next.trim() : '', model: desk.kind ?? '', settings: { ...pickedFor(card), ...settingsOf(card), ...turnedFor(card) } })
/** Most cards need a picture on the table. Somebody who is known here can be drawn on an empty one. */
const canBegin = card => Boolean(top()?.picture || drawsAgain(card) && inIt().length)
const forCard = card => ({ card: card.id, sheet: desk.sheet?.id ?? '', ...byHand(card), idea: byHand(card).idea || (writes(card) ? '' : wordsFor(card)) })

/** On an empty table a card that works on a picture stands beside the button and never in its place: whoever describes a picture uses its words too. */
const leads = card => Boolean(card && (top() || onlyWords(card)))

/** Enter draws, or opens the card that is offered, with the words in it. Where it would begin a download it goes to that button first, which says so; the next one presses it. */
function enter() {
  const wish = kindNow === 'offered' || kindNow === 'rest' ? offered(true) : null, card = leads(wish) && wish
  if (card) return accept(card, said())
  if (press().first && !key.disabled) return key.focus()
  begin()
}

/** One button for good: made anew between press and release, it would swallow the press that ends the typing of a number. */
const keySays = h('span'), keyFirst = h('small')
const key = h('button', { type: 'button', class: 'key', onclick: begin }, keySays, keyFirst)
const button = () => keySays.textContent && key
door.button = key
let kindNow = ''

/** Whoever opens the values wants to see them on the tools too, until they leave everything to the AI again. */
const deeper = depth => { if ((desk.depth === 'first') !== (depth === 'first')) choose({ depth }) }

/** What was turned and is not drawn yet can be read without opening the values. */
function tune() {
  const door = act('tune', say('desk.tune'), { onclick: () => { if (isTraced(top())) return take(top().card); if (mover(top())) { deeper('more'); return take(top().card) } Object.assign(desk, { turning: true, open: '' }); show(); deeper('more') } })
  door.append(...undrawnValues().slice(0, SEEN).map(({ name, was, to, by }) => h('b', { class: by ? '' : 'mine' }, `${name} ${was === '' ? '' : `${was} → `}${to}`)))
  return h('div', { class: 'acts hold' }, door, drawsWithActs())
}
const SEEN = 3

view(() => {
  form.hidden = desk.firstStart
  if (form.hidden) return
  const version = top(), begun = drawnFromWords(version), card = held(), tool = toolOn(), batch = laysOut(), feeding = atFeed(), number = batch ? openedIn(version) || 1 : 0
  const better = !desk.connecting && !desk.turning && !card && !tool && !desk.bringing && !desk.open ? offered() : null
  const kind = kindNow = !desk.opened ? 'none' : desk.connecting ? 'connect' : desk.turning ? 'dials' : card ? 'hand' : tool ? 'tool' : desk.bringing ? 'coming' : question() ? 'asked' : version ? better ? 'offered' : 'made' : 'rest'
  // a piece without cards that change a picture has nothing to say under one that was brought
  heedOnce(feeding)
  form.hidden = kind === 'made' && !better && isOwn(version) && !hears(version) && !paperNote()
  const shape = kind === 'hand' && version?.picture ? comesFirst(card) ?? card : kind === 'rest' ? desk.card : kind === 'made' && desk.next.trim() && !isDrawing() ? mover(version) ?? changer() : null
  const classes = document.body.classList
  classes.toggle('dials', kind === 'dials')
  classes.toggle('connect', kind === 'connect')
  classes.toggle('taken', kind === 'hand')
  classes.toggle('offered', leads(better))
  if ((['rest', 'dials', 'connect', 'hand'].includes(kind) || kind === 'tool' && liesBeside(tool) || kind === 'made' && isYours(version) || classes.contains('noted') && !tool) && !feeding && !leads(better)) form.dataset.lamp = version?.picture && !isDrawing() ? .5 : 1
  else delete form.dataset.lamp

  const blank = kind === 'rest' || kind === 'dials' && !version
  const shown = ['made', 'dials'].includes(kind) || kind === 'asked' && classes.contains('tall')
  const shows = { idea: blank || Boolean(begun && begun === version && shown), next: !(card && isWall(version)) && (['made', 'offered', 'asked', 'coming'].includes(kind) && !isYours(version) && (!['made', 'offered'].includes(kind) || hears(version)) || kind === 'dials' && Boolean(desk.next.trim()) || kind === 'hand' && canBegin(card) && writes(comesFirst(card) ?? card)) }
  const arriving = Object.values(desk.tasks).some(task => task.state === 'running')
  const waits = arriving && desk.waiting && desk.waiting.given.sheet === (desk.sheet?.id ?? '') && !desk.unsent

  idea.place.hidden = !shows.idea
  if (shows.idea) idea.show(desk.words, feeding ? say('feed.write') : blank ? desk.card !== desk.cards.find(onlyWords) && desk.card.example ? say('desk.example', desk.card) : say('desk.blank') : say('desk.title.words'), blank ? 'slip first' : 'said')
  const inside = blank ? null : head
  const strips = batch && !desk.turning && picturesOf(version).length > 1
  fill(stripPlace, strips && [spoken(), version.id, number, version.pieces], () => strips ? strip(version, number) : [])
  if (!feeding) {
    if (setPlace.parentElement !== form) signPlace.after(setPlace)
    setPlace.hidden = !batch || !['made', 'offered', 'asked'].includes(kind)
    if (!setPlace.hidden) layRows(version, number)
  } else if (setPlace.parentElement === form) setPlace.hidden = true
  if (inside && idea.place.parentElement !== head) head.prepend(idea.place)
  if (!inside && idea.place.parentElement === head) head.after(idea.place)

  if (desk.writing && kind === 'rest') { desk.writing = false; idea.text.focus({ preventScroll: true }) }
  head.className = `top ${['made', 'dials'].includes(kind) ? 'wraps' : ''}`
  const lack = shape && lacking(kind === 'rest' ? shape.models.find(one => one.id === model()) : kindOf(shape)), fetches = Boolean(lack?.bytes && ['rest', 'hand'].includes(kind))
  fill(givePlace, [spoken(), kind, card, tool, desk.kind, desk.given?.card], () => [given(kind, card, tool)].filter(Boolean))
  fill(headRest, [fetches && lackKey(lack), spoken(), kind, desk.card?.id, card, tool, version?.idea, begun?.id, begun === version, Object.keys(desk.touched).length, desk.model, begun?.turned, Boolean(desk.letGo), desk.sheet?.id, desk.under, desk.given?.card, drawsWith(), batch], () => tops(kind, card, tool, version, begun, fetches))
  // an own picture that stands upright has its cards beside it: there the one that fits comes first
  const aside = better && beside.matches && classes.contains('own') && classes.contains('flanked')
  if (desk.offered !== (aside ? better : null)) { desk.offered = aside ? better : null; show() }
  fill(offerPlace, better && !aside && [spoken(), better], () => better && !aside ? offer(better, said, leads(better)) : [])
  const [noteKey, note] = kind === 'made' && wallNote(version) || []
  fill(wallPlace, note && [spoken(), version.id, noteKey], () => note ? note() : [])
  const notes = kind === 'made' && !(classes.contains('tall') && !classes.contains('flat')) && isOwn(version)
  fill(paperPlace, notes && [spoken(), version.id], () => notes && paperNote() || [])
  fill(lackPlace, fetches && [spoken(), lackKey(lack), kind, shape.id], () => fetches ? [kind === 'hand' && h('div', { class: 'lack' }, lackAct()), lackRow(lack, () => kind === 'rest' ? wanted() : !waitsForModel(shape) && forCard(shape))] : [])
  const theirs = kind === 'rest' ? called() : null
  before.hidden = kind !== 'hand' && kind !== 'tool' && !theirs
  if (theirs || kind === 'hand' && drawsAgain(card)) castOf()
  fill(before, [spoken(), kind, card, tool, version?.id, tool && version?.picture, card && comesFirst(card)?.id, desk.kind, card && pickedFor(card), card && elsewhere(card)?.id, theirs, card && canBegin(card)], () => theirs ? [castOf()] : kind === 'hand' ? taken(card, version) : kind !== 'tool' ? [] : liesBeside(tool) ? besideSlip : [])

  underSlip(givePlace)

  const own = number && isBatch(version) && promptOf(version, number) !== version.prompt ? promptOf(version, number) : ''
  const since = turnedSince(begun === version ? begun : null), stand = own || (outside()?.written?.() ?? desk.prompt ?? since.prompt?.to ?? (since.idea ? '' : version?.prompt ?? ''))
  // under a cursor no word changes by itself
  const written = own || begun !== version || document.activeElement === prompt && prompt.value !== wordsAs(stand).slice(rating(stand).length) ? stand : wordsAs(stand), who = since.prompt && since.prompt.by !== 'person' ? since.prompt.by : version?.written_by
  body.hidden = isWall(version) && kind === 'made' || !since.prompt && isUnread(version) || !(shown && (written || desk.prompt !== null) && (who || kind === 'dials' || isYours(version) || version && readOther(version)))
  const mine = Boolean(since.prompt ? since.prompt.by === 'person' : desk.prompt !== null || version?.wrote || !who && !(version && readOther(version))), yours = begun === version && !isDrawing() && !own
  const added = !mine && !since.prompt && !since.idea && version?.added
  const folded = !desk.reads && who !== HERE && !wide.matches && (phone.matches || !classes.contains('tall') && !batch) && desk.prompt === null
  const lead = rating(written), rated = lead || rating(version?.prompt ?? ''), plain = written.slice(lead.length)
  prompt.dataset.lead = lead
  fill(body, [spoken(), body.hidden, !body.hidden && notedKey(version), lead, rated, desk.sheet?.id, version?.id, who, mine, yours, added, desk.reads, folded && plain, own && number, number && near()], () => {
    if (body.hidden) return []
    const from = own ? say('batch.prompt_of', { number }) : whose(who, mine, version), whole = on => () => { desk.reads = on; show() }
    all = act('more', say(desk.reads ? 'desk.read_less' : 'desk.read_all'), { class: `reads ${desk.reads ? 'less' : ''}`, onclick: whole(!desk.reads) })
    return [added && h('p', { class: 'added' }, added), folded ? h('div', { class: 'folded' }, h('span', { class: 'quiet' }, from), h('button', { type: 'button', class: 'glimpse', lang: 'en', onclick: whole(true) }, plain), all)
      : [h('div', { class: 'top' }, h('label', { class: 'quiet', for: 'prompt' }, from), rated && ages(rated, lead, plain, yours), h('div', { class: 'acts' }, number > 0 && version.idea && !isDrawing() && aiAct('again', 'imagine', () => ({ idea: version.idea, sheet: desk.sheet.id, number, card: version.card }), toFeed), !number && all)), prompt, number > 0 && all], under(version, who, mine)]
  })
  const drawn = kind === 'made' && version.state === 'done' && version.card && version
  fill(signPlace, drawn && [spoken(), version.id, notedKey(drawn)], () => drawn ? letters(drawn) : [])
  body.classList.toggle('whole', desk.reads)
  if (!body.hidden && !folded) {
    if (prompt.value !== plain) prompt.value = plain
    prompt.readOnly = !yours
    prompt.classList.toggle('changed', desk.prompt !== null)
    fit(prompt)
    const gave = giveWay(), longer = prompt.scrollHeight > prompt.clientHeight + 2
    prompt.classList.toggle('longer', longer && !desk.reads)
    if (longer) wholeLines()
    all.hidden = !longer && !desk.reads && !gave
  }
  const its = ['rest', 'made', 'dials'].includes(kind) && outside(), about = its && its.about()
  beyond.hidden = !about
  fill(beyond, about && [spoken(), about.key], () => about ? about.make() : [])
  rows.hidden = kind !== 'dials'

  const { says = '', first: needed, time, off } = press(), first = needed || time
  if (keySays.textContent !== says) keySays.textContent = says
  if (keyFirst.textContent !== (first || '')) keyFirst.textContent = first || ''
  key.disabled = Boolean(off || desk.sending)
  key.classList.toggle('low', leads(better))
  key.classList.toggle('second', feeding && near()?.way === 'listens')
  key.hidden = !says
  say_.hidden = !(shows.next || kind === 'made' || kind === 'asked' || kind === 'dials' && waits)
  next.place.hidden = !shows.next
  if (shows.next) next.show(desk.next, card ? card.example ? say('desk.example', card) : say('desk.next') : kind === 'asked' ? say(question().choices.length ? 'desk.tell_what' : 'desk.answer_here') : isDrawing() && !batch ? say('desk.meanwhile') : filmOf(version) ? say('clip.more') : !begun ? say('desk.what') : isWall(version) ? say('card.draft_wall.next') : say(number ? 'batch.next' : 'desk.next'), 'slip')
  // with a card in the hand the sentence is the first thing under its name
  const onTop = kind === 'hand' && shows.next
  if (onTop !== (next.place.parentElement !== say_)) onTop ? givePlace.before(next.place) : say_.prepend(next.place)
  if (onTop) say_.hidden = true
  fill(sayRest, [spoken(), say_.hidden, kind, Boolean(begun), Boolean(says), Boolean(waits), begun?.turned, isTraced(version), drawsWith(), batch], () => say_.hidden ? [] : waits ? later() : ['dials', 'hand'].includes(kind) ? [] : [kind === 'made' && !batch && (begun || isTraced(version)) && tune(), button()])
  const anew = kind === 'made' && !batch && shows.next && !waits && Boolean(desk.next.trim()) && Boolean(version?.picture) && Boolean(begun) && !isDrawing()
  anewPlace.hidden = !anew
  fill(anewPlace, anew && [spoken()], () => anew ? [act('pen', say('desk.draw_new'), { onclick: drawNew })] : [])

  fill(hands, kind === 'rest' && !waits && [spoken(), desk.card.id, desk.touched], () => kind === 'rest' && !waits ? samples(set) : [])
  foot.hidden = !['rest', 'hand'].includes(kind)
  const refilled = fill(foot, foot.hidden ? '' : [spoken(), kind, shows.next, Boolean(says), Boolean(waits), desk.card, desk.touched, desk.model, feeding && lineKey()], () => foot.hidden ? [] : kind === 'rest' ? waits ? later() : feeding ? line(button()) : [shapes(), howMany(set), button()] : [shows.next ? null : version && (version.picture || !takes(card, 'solid')) ? act('image', say(card.id === linesCard()?.id ? 'desk.mine.photo' : takes(card, 'areas') ? 'desk.mine.lines' : 'desk.mine.picture'), { onclick: choosePicture }) : act('pictures', say('desk.mine'), { onclick: () => openEnvelope('mine') }), button()])
  if (refilled && feeding) fitLine()
  showMenus(feeding)
  ways.hidden = kind !== 'connect'
  fill(ways, ways.hidden ? '' : [spoken(), desk.letterOut, desk.letterText, !hasWords(), Boolean(desk.speaks), desk.offers.has('list_ai'), others()], () => ways.hidden ? [] : connect())
})

const wide = matchMedia('(min-width: 1101px)'), phone = matchMedia('(max-width: 560px)'), beside = matchMedia('(min-width: 561px) and (max-width: 1100px)')
new ResizeObserver(show).observe(form)
let all = null

/** The very words the model gets, open and in English. Whoever writes in them holds them. */
const prompt = h('textarea', { id: 'prompt', class: 'prompt', name: 'prompt', lang: 'en', rows: 1, spellcheck: false,
  oninput: event => { const words = event.target.value; word(words.trim() && event.target.dataset.lead + words) },
  onkeydown: event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); begin() } }, onblur: event => { event.target.scrollTop = 0; if (!event.target.value.trim()) { desk.prompt = null; show() } } })

function word(words) {
  desk.prompt = words
  words ? turn({ prompt: words }) : show()
}

/** Whether the picture is for all ages: one touch takes it off and puts it back. */
const ages = (rated, lead, plain, yours) => h('button', { type: 'button', class: 'opt ages', 'data-pen': 'ring', 'aria-pressed': String(Boolean(lead)), disabled: !yours, onclick: () => word(lead ? plain : rated + plain) }, say('words.all_ages'))

/** Over the feed the words and the line under them are one slip of paper, and the menus open from it. */
const dock = h('div', { class: 'dock' }, fox(), h('div', { class: 'paper' })), likePlace = h('div', { class: 'theirs' })

function heedOnce(feeding) {
  dock.hidden = !feeding
  dock.classList.toggle('has-words', Boolean(desk.words) && !isSaid())
  if (desk.marks && feeding) { desk.marks = false; if (document.activeElement === idea.text && isSaid()) idea.text.select() }
  const like = feeding && likeNow()
  likePlace.hidden = !like
  fill(likePlace, like && [spoken(), like.name], () => like ? [h('p', { title: like.prompt }, h('span', {}, say('desk.wrote', { who: like.who })), ' ', h('span', { lang: 'en' }, like.prompt)), act('close', say('feed.only_mine'), { title: say('feed.only_mine'), 'aria-label': say('feed.only_mine'), onclick: () => { desk.like = null; show() } })] : [])
  if (feeding === (foot.parentElement === dock)) return
  if (feeding) { form.prepend(dock); dock.append(idea.place, likePlace, foot); dock.after(glass) }
  else { anewPlace.after(foot); head.after(idea.place) }
}

const headRest = h('div', { class: 'contents' }), sayRest = h('div', { class: 'contents' })
head.append(headRest)
say_.append(sayRest)

/** The same line as in the title, for a sheet too narrow to hold it there: it stands under the person's sentence. */
const given = (kind, card, tool) => kind === 'hand' ? giveAct(card, () => kindOf(card)?.id ?? '') : kind === 'tool' && liesBeside(tool) ? giveAct(cardOf(tool)) : null

/** A tool that brings a slip of its own takes the line in under it. */
function underSlip(line) {
  const own = before.querySelector('.slip'), drawn = [...before.children].find(one => one.shadowRoot?.querySelector('slot[name=given]'))
  line.slot = drawn ? 'given' : ''
  if (own) own.nextElementSibling === line || own.after(line)
  else if (drawn) line.parentElement === drawn || drawn.append(line)
  else if (line.nextElementSibling !== before) before.before(line)
}

const undo = () => desk.letGo && act('undo', say('desk.take_back'), { onclick: takeBack })

const title = () => desk.card === desk.cards.find(onlyWords) ? say('desk.title.words') : desk.card.name

function tops(kind, card, tool, version, begun, fetches) {
  const away = () => { putDown(); show() }
  if (kind === 'rest') return [h('h2', {}, h('label', { for: 'words' }, title())), h('div', { class: 'acts' }, !laysOut() && fetches && lackAct(), !laysOut() && tune(), desk.under && act('back', say('desk.never_mind'), { onclick: () => lift(desk.under) }))]
  if (kind === 'hand') return [...heading(card.name, away, say, given(kind, card, tool)).children]
  if (kind === 'tool') return liesBeside(tool) ? [...heading(nameOfTool(tool), leave, say, given(kind, card, tool)).children] : []
  if (!['made', 'dials'].includes(kind)) return []
  return [
    !version && h('h2', {}, h('label', { for: 'words' }, title())),
    begun !== version && version?.idea && version.idea !== desk.sheet.title && h('span', { class: 'said', lang: languageOf(version.idea) }, version.idea),
    kind === 'made' ? [!laysOut() && (begun || isTraced(version)) && tune(), undo()] : h('div', { class: 'acts' },
      !desk.card.page && hasNodes(top()) && act('inside', say('desk.in_comfy'), { href: `/?underlight=${desk.sheet?.id ?? `new&card=${encodeURIComponent(desk.card.id)}`}`, target: 'underlight-editor' }),
      !desk.card.page && desk.given?.card === desk.card.id && giveAct(desk.card, model),
      act('close', say('desk.close'), { onclick: () => { desk.turning = false; show() } }))
  ]
}

/** A card in the hand that needs a picture first, or one touch and no tool. */
function taken(card, version) {
  const doing = comesFirst(card)
  const kinds = (doing ?? card).models
  if (version?.picture) desk.kind = wayFor(doing ?? card, kinds, version)
  return [
    h('p', { class: 'line' }, doing ? say('desk.first_this', { card: doing.name }) : version?.picture && waitsForModel(card) && known(`card.${card.id}.waits`) ? say(`card.${card.id}.waits`) : card.line),
    !drawsAgain(card) && (!version?.picture || !doing && !writes(card)) && h('div', { class: `large ${version?.picture ? 'where-room' : ''}` }, pair(card)),
    ...(version?.picture || drawsAgain(card)) && !doing ? choicesOf(card) : [],
    drawsAgain(card) && canBegin(card) && shapes(card.settings.find(setting => setting.id === 'shape'), pickedFor(card).shape ?? 'wide', name => pick(card, 'shape', name), Boolean(pickedFor(card).shape)),
    version?.picture && !doing && card.pictures?.good && h('img', { class: 'good', src: card.pictures.good, alt: '' }),
    version?.picture && kinds.length > 1 && h('div', { class: 'several', role: 'group', 'aria-label': (doing ?? card).name }, ...kinds.map(one => choice(named(one.name, one.good_for), { chosen: one.id === desk.kind, yours: chosenWay() === one.id, onclick: () => chooseWay(one.id) }))),
    !doing && linesRulers(card, version, desk.kind),
    version?.picture && !doing && !kindOf(card)?.lacks && cost(card, kindOf(card))
  ]
}

const later = () => [h('p', { class: 'line' }, say('desk.when_ready')), h('button', { type: 'button', class: 'key low', onclick: forget }, say('desk.never_mind'))]

const SHAPE = { wide: [28, 19], square: [20, 20], tall: [15, 21] }

/** The three shapes. Every other size is a number of one's own. */
function shapes(shape = presets().find(preset => preset.id === 'shape'), now = shape && wordOf(shape), choose = name => set(shape.stands_for[name]), yours = 'width' in desk.touched) {
  if (!shape) return h('span')
  return h('div', { class: 'shapes', role: 'radiogroup', 'aria-label': shape.name }, ...Object.entries(SHAPE).filter(([name]) => name in shape.options).map(([name, [width, height]]) => h('label', { class: `opt ${yours ? 'yours' : ''}`, 'data-pen': 'ring' },
    h('input', { type: 'radio', name: 'shape', value: name, checked: name === now, onchange: () => choose(name) }), h('i', { style: `width:${width}px;height:${height}px` }), h('span', {}, shape.options[name]))))
}

/** A tool on the picture may have words of its own for the AI. */
const hasWords = () => desk.speaks ? desk.speaks.said() : Boolean(forAi().given.idea)

/** What is written under a picture is for the card that would follow it, everything else for the picture itself. */
function forAi() {
  const follows = top()?.picture && desk.next.trim() && (mover(top()) ?? changer())
  return follows ? { given: { idea: desk.next.trim(), card: follows.id, model: '', settings: {}, sheet: desk.sheet.id }, by: kindOf(follows).id } : { given: isWall(top()) ? forNextWall(top(), wanted()) : wanted(), by: model() }
}

function connect() {
  const answer = h('textarea', { id: 'answer', rows: 1, placeholder: say('desk.answer'), 'aria-label': say('desk.answer'), oninput: () => { go.hidden = !answer.value.trim(); place.classList.toggle('empty', !answer.value) } })
  const place = h('div', { class: 'slip empty', onclick: () => answer.focus() }, answer)
  written(answer)
  const go = h('button', { type: 'button', class: 'key', hidden: true, onclick: () => answered(answer.value) }, desk.speaks?.does ?? (desk.card.page ? say(`card.${desk.card.id}.begins`) : say('desk.draw')))
  return [
    desk.offers.has('list_ai') && h('div', {}, h('h2', {}, say('desk.title.hands')), h('p', { class: 'quiet' }, say('desk.hands')), h('div', { class: 'programs' }, ...others().map(program => act('plug', program.name, { class: program.connected ? 'ai' : '', onclick: () => openDrawer('ai', program.connected ? '' : program.id) })), act('more', say('desk.ai.any'), { onclick: () => openDrawer('ai') }))),
    h('div', {}, h('h2', {}, say('desk.title.chats')), h('p', { class: 'quiet' }, say(desk.letterOut ? desk.letterText ? 'desk.copy.by_hand' : 'desk.copied' : 'desk.chats')),
      desk.letterText && h('textarea', { id: 'letter', class: 'letter', readOnly: true, rows: 3, onfocus: event => event.target.select() }, desk.letterText),
      desk.letterOut && pictures(desk.speaks?.pictures?.() ?? []),
      h('button', { type: 'button', class: 'key', disabled: !hasWords(), onclick: () => { const { given, by } = forAi(); copyLetter(given, by) } }, say('desk.copy')), place, go)
  ]
}
