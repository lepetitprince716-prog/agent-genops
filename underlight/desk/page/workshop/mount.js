import { $, h } from '../dom.js'
import { ask, hear, say, speak, spoken, told } from '../server.js'
import { desk, nameOf, show, top, view } from '../state.js'
import { act as send, repair } from '../actions.js'
import { hold } from '../taking.js'
import { openDrawer } from '../drawer.js'
import { readingSheet, startReading } from './reading.js'
import { keepingSheet, startKeeping } from './keeping.js'
import { act } from './parts.js'

document.head.append(h('link', { rel: 'stylesheet', href: '/underlight/page/workshop/workshop.css' }))

desk.leaves = { reading: readingSheet, keeping: keepingSheet }
desk.workflows = { bring: bringWorkflow, carries }

const line = h('section', { id: 'own-cards', 'aria-live': 'polite', hidden: true })
$('work').append(line)

/** The new names of a card have to be there before it is shown. */
async function learnNames() {
  await speak(spoken())
  await desk.learnCards?.()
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

const isHere = () => desk.running?.sheet === desk.sheet?.id && desk.sheet
const refused = new Set()

view(() => {
  follow()
  const { steps, keep = [], brought } = isHere() ? desk.running : {}
  const carried = desk.carries?.sheet === desk.sheet?.id && desk.sheet && desk.carries
  const could = !steps && keep.length + Boolean(brought) > 1 && keep.length && top()?.state === 'done' && !refused.has(desk.sheet.id)
  const mine = desk.cards.find(card => card.own && card.id === (desk.hand || !desk.sheet && desk.card?.id))
  const kind = steps ? 'steps' : carried ? 'carried' : could && !mine ? 'could' : mine ? 'mine' : ''
  line.hidden = !kind || Boolean(desk.open)
  const key = JSON.stringify([kind, spoken(), steps, carried?.file, keep.length, top()?.state, mine?.id, desk.given === mine?.id])
  if (line.dataset.key === key) return
  line.dataset.key = key
  line.replaceChildren(...!kind ? [] : kind === 'mine' ? ofMine(mine) : kind === 'steps' ? going(steps) : kind === 'carried'
    ? [h('p', {}, say('workshop.page.carried')), act('inside', say('workshop.page.look'), { onclick: () => { desk.carries = null; startReading({ file: carried.file, picture: carried.address }) } })]
    : [h('p', {}, say('workshop.page.could_keep', { count: keep.length })), act('file', say('workshop.page.keep'), { onclick: () => startKeeping(desk.running) }), h('button', { type: 'button', class: 'key low', onclick: () => { refused.add(desk.sheet.id); show() } }, say('workshop.page.not_now'))])
})

/** A card of the person's own in their hand: it can be given to somebody, and put away. */
function ofMine(card) {
  return [
    h('p', {}, say(desk.given === card.id ? 'workshop.page.given' : 'workshop.page.yours', { name: card.name })),
    act('save', say('workshop.page.give'), { onclick: async () => {
      const made = await send('give_card', { card: card.id })
      if (!made) return
      desk.given = card.id
      h('a', { href: made.show, download: `${card.name}.json` }).click()
      show()
    } }),
    h('button', { type: 'button', class: 'key low', onclick: async () => { if (await send('put_card_away', { card: card.id })) { Object.assign(desk, { hand: '', card: desk.cards.find(other => other.id === 'text_to_picture') ?? desk.cards[0] }); show() } } }, say('workshop.page.put_away'))
  ]
}

function going(steps) {
  const trouble = steps.trouble && told(steps.trouble)
  const said = trouble ? trouble.say : steps.waits === 'mark' ? say('workshop.page.mark', { words: steps.idea }) : say('workshop.page.going', { step: steps.step })
  return [
    h('p', {}, h('b', {}, `${steps.name} ${steps.at}/${steps.of}`), h('span', {}, said)),
    trouble && trouble.repairs.filter(offered => desk.offers.has(offered.do) && offered.do !== 'wait').slice(0, 1).map(offered => h('button', { type: 'button', class: 'key', onclick: () => repair(trouble, offered, openDrawer) }, offered.say)),
    (trouble || steps.waits) && h('button', { type: 'button', class: 'key low', onclick: () => send('skip_step', { sheet: desk.sheet.id }) }, say('workshop.page.skip'))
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
