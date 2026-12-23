import { $, h } from '../dom.js'
import { ask, hear, say, speak, spoken, told } from '../server.js'
import { desk, nameOf, onlyWords, show, top, view } from '../state.js'
import { act as send, repair } from '../actions.js'
import { hold } from '../taking.js'
import { toolOn } from '../hand.js'
import { set } from '../dials.js'
import { pick, pickedFor } from '../moved/moved.js'
import { openDrawer } from '../drawer.js'
import { readingSheet, startReading } from './reading.js'
import { keepingSheet, startKeeping } from './keeping.js'
import { aside, changingSheet, lacks, lies, look, lookAside, startChanging, takeOut } from './changing.js'
import { act } from './parts.js'
import { relight } from '../light.js'

document.head.append(h('link', { rel: 'stylesheet', href: '/underlight/page/workshop/workshop.css' }))

desk.leaves = { reading: readingSheet, keeping: keepingSheet, changing: changingSheet }
desk.workflows = { bring: bringWorkflow, carries, carried: carriedNote, aside }

const line = h('section', { id: 'own-cards', 'aria-live': 'polite', hidden: true })
$('work').append(line)

// the sheet comes up from below, and its light with it
$('spread').addEventListener('animationend', relight)

/** The new names of a card have to be there before it is shown. */
async function learnNames() {
  await speak(spoken())
  await desk.learnCards?.()
  const mine = inHand()
  if (mine && !desk.changing) look(mine.id)
  lookAside()
  show()
}

hear('cards', learnNames)
hear('steps', ({ sheet, steps }) => { if (sheet === desk.sheet?.id) { desk.running = { sheet, steps }; waitForHand(); show() } })
hear('workflow', ({ workflow }) => { if (workflow === desk.reading?.id) startReading({ workflow }) })

/** ComfyUI's editor sends a workflow here and opens the page with its number. */
let called = new URLSearchParams(location.search).get('workflow')
view(() => {
  if (!called || !desk.opened) return
  const workflow = called, address = new URL(location)
  called = ''
  address.searchParams.delete('workflow')
  history.replaceState(null, '', address)
  startReading({ workflow })
})

let asked = ''
/** Asked once for every picture that is finished: how far a card is on this sheet, and whether these steps could be kept. */
async function follow() {
  const version = top(), key = version?.state === 'done' ? nameOf(desk.sheet.id, version.id) : ''
  if (!key || key === asked || !desk.offers.has('steps_on')) return
  asked = key
  const answer = await ask('steps_on', { sheet: desk.sheet.id })
  if (!answer.ok || asked !== key) return
  desk.running = { sheet: desk.sheet.id, steps: answer.result.steps, keep: answer.result.could_keep, brought: answer.result.begins_with }
  waitForHand()
  show()
}

let handed = ''
/** A step that has to be shown where: the tracing paper lies there by itself, with its words on it. */
function waitForHand() {
  const { sheet, steps } = desk.running, version = top()
  if (!steps || steps.waits !== 'mark' || version?.state !== 'done' || handed === `${sheet} ${steps.at}`) return
  handed = `${sheet} ${steps.at}`
  desk.next = steps.idea
  hold('slipOn', nameOf(sheet, version.id) + version.picture)
}

const inHand = () => desk.cards.find(card => card.own && card.id === (desk.hand || !desk.sheet && desk.card?.id))

let looked = ''
/** A file that was put into its folder by hand, or came down, is there the next time somebody looks. */
view(() => {
  const mine = desk.opened && inHand(), key = mine ? `${mine.id} ${Object.values(desk.tasks).filter(task => task.state === 'done').length}` : ''
  if (key === looked) return
  looked = key
  if (mine) look(mine.id)
})
addEventListener('focus', () => { const mine = inHand(); if (mine && lacks(mine.id).length) look(mine.id) })
view(() => { if (desk.opened && !desk.putAway) { desk.putAway = []; lookAside() } })

const isHere = () => desk.running?.sheet === desk.sheet?.id && desk.sheet
const refused = new Set()

/** What is missing is told where every way to it lies, not in a note above the words. */
view(() => {
  const wanted = desk.trouble?.code === 'file_needed' && inHand()
  if (wanted) { desk.trouble = null; return chooseFile(wanted, filesOf(wanted).find(({ name }) => !fileFor(wanted, name)) ?? filesOf(wanted)[0]) }
  const mine = desk.trouble?.code.startsWith('own_card_lacks') && desk.trouble.tried !== 'change_card' && inHand()
  if (!mine || desk.changing) return
  desk.trouble = null
  startChanging(mine.id)
})

let shown = ''
/** A card that was just made may lie below the edge of its envelope. */
view(() => {
  if (!desk.fresh || desk.fresh === shown) return
  requestAnimationFrame(() => {
    const card = document.querySelector('#spread .card.fresh')
    if (card) { shown = desk.fresh; card.scrollIntoView({ block: 'center' }) }
  })
})

view(() => {
  follow()
  const { steps, keep = [], brought } = isHere() ? desk.running : {}
  const carried = desk.carries?.sheet === desk.sheet?.id && desk.sheet && !desk.hand && !toolOn() && desk.carries
  const could = !steps && !document.body.classList.contains('tooled') && !toolOn() && !desk.connecting && keep.length > 1 && top()?.state === 'done' && !refused.has(desk.sheet.id)
  const mine = inHand(), beside = document.body.classList.contains('own') && document.body.classList.contains('flanked')
  if (mine || desk.gone && desk.gone.on !== lies()) desk.gone = null
  const kind = steps ? 'steps' : carried ? beside ? '' : 'carried' : mine ? 'mine' : desk.gone ? 'gone' : could ? 'could' : ''
  line.hidden = !kind || Boolean(desk.open)
  const key = JSON.stringify([kind, spoken(), steps, carried?.file, keep.length, top()?.state, mine?.id, mine && [lacks(mine.id), desk.turning, filesOf(mine).map(({ name }) => fileFor(mine, name))], desk.given?.card === mine?.id, desk.gone])
  if (line.dataset.key === key) return
  line.dataset.key = key
  line.replaceChildren(...!kind ? [] : kind === 'mine' ? ofMine(mine) : kind === 'steps' ? going(steps) : kind === 'carried' ? carriedNote()
    : kind === 'gone' ? [h('p', {}, say('workshop.page.is_away', { name: desk.gone.name })), act('undo', say('workshop.page.take_out'), { onclick: () => takeOut(desk.gone.put_away) })]
    : [h('p', {}, say('workshop.page.could_keep', { count: keep.length })), act('file', say('workshop.page.keep'), { onclick: () => startKeeping(desk.running) }), h('button', { type: 'button', class: 'key low', onclick: () => { refused.add(desk.sheet.id); show() } }, say('workshop.page.not_now'))])
})

/** A picture that carries its workflow says so where its paper would be spoken of. */
function carriedNote() {
  const its = desk.sheet && desk.carries?.sheet === desk.sheet.id && desk.carries
  return its && [h('p', {}, say('workshop.page.carried')), act('file', say('workshop.page.look'), { onclick: () => { desk.carries = null; startReading({ file: its.file, picture: its.address }) } })]
}

/** A card of the person's own in their hand: what it still needs, and what one can do with the card itself. */
function ofMine(card) {
  const missing = lacks(card.id), given = desk.given?.card === card.id
  const title = !desk.turning && card.settings.find(setting => setting.id === 'title' && setting.kind === 'words')
  return [
    title && h('label', {}, title.name, h('input', { type: 'text', class: 'says', value: desk.touched.title ?? title.default ?? '', onchange: event => set({ title: event.target.value }) })),
    ...filesOf(card).map(file => fileRow(card, file)),
    given ? h('p', {}, say('workshop.page.given', { file: desk.given.file })) : missing.length ? h('p', {}, missing.length > 1 ? say('workshop.page.lacks_some', { count: missing.length }) : say('workshop.page.lacks', { what: missing[0] })) : h('span', { class: 'free' }),
    missing.length ? act('save', say('workshop.page.get'), { onclick: () => startChanging(card.id) }) : act('tune', say('workshop.page.change'), { onclick: () => startChanging(card.id) }),
    act('file', say('workshop.page.give'), { onclick: () => give(card) })
  ].filter(Boolean)
}

const KINDS = { picture: 'image/*', clip: 'video/*', sound: 'audio/*', model: '.glb,.gltf,.obj,.fbx' }
const chooser = h('input', { type: 'file', hidden: true })
document.body.append(chooser)

const filesOf = card => Object.entries(card.takes).filter(([, what]) => what === 'file').map(([name]) => ({ name, kind: name.replace(/_\d+$/, '') }))
const fileFor = (card, name) => (onlyWords(card) ? desk.touched : pickedFor(card))[name]

/** What a card takes beside the picture on the table: chosen here, laid into ComfyUI's input folder, and named in the drawing. */
function chooseFile(card, { name, kind }) {
  chooser.accept = KINDS[kind] ?? ''
  chooser.value = ''
  chooser.onchange = async () => {
    const [file] = chooser.files, form = new FormData()
    if (!file) return
    form.append('image', file, file.name)
    form.append('subfolder', 'underlight')
    form.append('type', 'input')
    const answer = await fetch('/upload/image', { method: 'POST', body: form }).catch(() => null)
    if (!answer?.ok) { desk.closed = !answer; return show() }
    const laid = await answer.json(), path = `${laid.subfolder}/${laid.name}`
    if (!onlyWords(card)) return pick(card, name, path)
    if (!Object.values(card.takes).includes('words')) desk.words = file.name.replace(/\.\w+$/, '')
    set({ [name]: path })
  }
  chooser.click()
}

const fileRow = (card, file) => {
  const has = fileFor(card, file.name)
  return h('div', { class: 'file' }, h('span', {}, say(`workshop.page.${file.kind in KINDS ? file.kind : 'other'}`)), h('button', { type: 'button', class: `slip ${has ? '' : 'empty'}`, onclick: () => chooseFile(card, file) }, has ? has.split('/').pop() : say('workshop.page.pick')))
}

/** ComfyUI names the file by itself when it is only linked, so it is fetched first. */
async function give(card) {
  const made = await send('give_card', { card: card.id })
  if (!made) return
  const file = made.file.split(/[\\/]/).pop(), address = URL.createObjectURL(await (await fetch(made.show)).blob())
  h('a', { href: address, download: file }).click()
  setTimeout(() => URL.revokeObjectURL(address), 60000)
  desk.given = { card: card.id, file }
  show()
}

function going(steps) {
  const trouble = steps.trouble && told(steps.trouble)
  const said = trouble ? trouble.say : steps.waits === 'mark' ? say('workshop.page.mark', { words: steps.idea }) : say('workshop.page.going', { step: steps.step })
  return [
    h('p', {}, h('b', {}, `${steps.name} ${steps.at}/${steps.of}`), h('span', {}, said)),
    trouble && trouble.repairs.filter(offered => desk.offers.has(offered.do) && offered.do !== 'wait').slice(0, 1).map(offered => h('button', { type: 'button', class: 'key', onclick: () => repair(trouble, offered, openDrawer) }, offered.say)),
    (trouble || steps.waits) && h('button', { type: 'button', class: 'key low', onclick: () => { if (desk.next === steps.idea) desk.next = ''; send('skip_step', { sheet: desk.sheet.id }) } }, say('workshop.page.skip'))
  ].flat().filter(Boolean)
}

/** A workflow is a page of text, a picture may carry one. True when the file is only a workflow and brings no picture. */
async function bringWorkflow(file) {
  if (/\.json$/i.test(file.name) || file.type === 'application/json') {
    let document
    try { document = JSON.parse(await file.text()) } catch { document = {} }
    startReading({ document, title: file.name.replace(/\.json$/i, '') })
    return true
  }
  if (desk.leaves[desk.open]) Object.assign(desk, { open: '', reading: null, keeping: null })
  return false
}

/** The editor writes the workflow before the pixels, so the beginning of the file tells. */
async function carries(file, uploaded, sheet) {
  if (!/\.(png|webp|jpe?g)$/i.test(file.name) || !desk.offers.has('read_workflow')) return
  const beginning = await file.slice(0, 4e6).text()
  if (!/"class_type"|"last_node_id"|"nodes"\s*:/.test(beginning)) return
  desk.carries = { sheet, file: uploaded, address: `/view?${new URLSearchParams({ filename: uploaded.split('/').pop(), subfolder: uploaded.split('/').slice(0, -1).join('/'), type: 'input' })}` }
  show()
}
