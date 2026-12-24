import { app } from '/scripts/app.js'
import { ask, say } from './hub.js'
import { lampsHere } from './lamps.js'
import { notByHand, readAgain, turn } from './live.js'
import { showPicture } from './moment.js'
import { closeSlip, copyLetter, note, showSlip } from './slip.js'
import { markOf, quietly } from './table.js'
import { markYellow } from './yellow.js'

const laidOut = new Map()

export const current = () => markOf(app.graph)
/** What the desk drew it with. A sheet that did not come from there has none. */
const settled = () => current()?.settings ?? {}

const root = () => app.graph.rootGraph ?? app.graph
const hosts = () => root().nodes.filter(node => node.properties?.underlight)
/** A card handed out as a file has no sheet, so what is known of it goes by its card and its kind of picture. */
const nameOf = mark => mark?.sheet ? `${mark.sheet} ${mark.version}` : `card ${mark?.card} ${mark?.choice}`
export const facts = () => laidOut.get(nameOf(current()))

/** Finding a field asks ComfyUI for every row of every sheet, and a pull asks for all of them at every move. What was found is good for a moment. */
const GOOD_FOR = 40
let found = new Map(), until = 0, of = null
function remembered(key, find) {
  const mark = current()
  if (mark !== of || performance.now() > until) found = new Map(), of = mark, until = performance.now() + GOOD_FOR
  const its = found.get(key) ?? find()
  if (its) found.set(key, its)
  return its
}

/** The field a person changes, by the name the recipe gives it. A card of one part shows the part's own field. */
export const widget = name => remembered(`one ${name}`, () => findWidget(name))
function findWidget(name) {
  const [part, field] = current()?.recipe.bind?.[name]?.[0].split('.') ?? []
  for (const node of hosts()) {
    const found = node.widgets?.find(each => each.name === name || (each.name === field && node.properties.underlight === part))
    if (found) return { node, widget: found }
  }
}

/** The node of a part, at any depth: `2:2105:2021`. */
function nodeOf(part) {
  const path = Object.entries(current().parts ?? {}).find(([, name]) => name === part)?.[0].split(':') ?? []
  let node = null
  for (let graph = root(); graph && path.length; graph = node?.subgraph) node = graph.getNodeById(path.shift())
  return path.length ? null : node
}

/** Every field a value stands in: the one outside, or those inside that it goes to. */
export const fields = name => remembered(`all ${name}`, () => { const all = findFields(name); return all.length ? all : null }) ?? []
function findFields(name) {
  const outside = widget(name)
  if (outside) return [outside.widget]
  return (current()?.recipe.bind?.[name] ?? []).map(place => {
    const [part, field] = place.split('.')
    return nodeOf(part)?.widgets?.find(each => each.name === field)
  }).filter(Boolean)
}

/** For each worn style the fields of its strength. A model in two halves wears each style twice, and one that is only words has none. */
export const strengths = () => remembered('strengths', findStrengths)
function findStrengths() {
  const parts = Object.values(current()?.parts ?? {})
  let number = 0
  return (settled().styles ?? []).map(style => {
    if (!('strength' in style)) return []
    const name = `style_${++number}`
    return parts.filter(part => part === name || part.startsWith(`${name}_`)).map(part => nodeOf(part)?.widgets?.find(({ name }) => name === 'strength_model')).filter(Boolean)
  })
}

/** The worn styles with the strengths that stand in ComfyUI's fields. */
export const worn = () => strengths().map(([field], place) => ({ ...settled().styles[place], ...field && { strength: field.value } }))

/** The settings that stand on the sheet as fields. A sheet from before the dials has words for them instead. */
const onSheet = () => [...new Set([...(facts()?.dials ?? []), ...Object.keys(facts()?.own ?? {}), 'shape', 'how_much', 'seed'])].filter(name => fields(name).length)

/** A choice of the card is known by its option, and the graph may have another word for it. */
export const wordFor = (name, value) => facts()?.own?.[name]?.[value] ?? value
export const valueOf = name => {
  const { value } = fields(name)[0]
  return Object.entries(facts()?.own?.[name] ?? {}).find(([, word]) => word === value)?.[0] ?? value
}

/** What one may write beside the prompt and did not, such as what should not be there. No version speaks of it as long as it is empty. */
export const unwritten = () => Object.fromEntries(Object.keys(current().recipe.bind ?? {}).filter(name => name !== 'prompt' && !(name in settled()) && !facts()?.stands_for?.includes(name) && fields(name)[0]?.type === 'customtext').map(name => [name, '']))

export function values() {
  const settings = { ...settled() }
  for (const name of onSheet()) settings[name] = valueOf(name)
  for (const name of Object.keys(unwritten())) if (fields(name)[0].value) settings[name] = fields(name)[0].value
  if (settings.styles?.length) settings.styles = worn()
  const lamps = lampsHere()
  if (lamps) settings.lamps = lamps
  return { words: widget('prompt')?.widget.value ?? facts()?.words ?? '', model: current().choice, settings }
}

/** What the server says about the version in front. */
export const keep = laid => laidOut.set(`${laid.sheet} ${laid.version}`, laid)

/** Lay a version of a sheet into the editor, in the tab that is open. */
export async function open(sheet, version = '', changes = {}) {
  const laid = await ask('lay_sheet', { sheet, version, ...changes })
  keep(laid)
  await app.loadGraphData(laid.document, true, true, tabOf(laid.sheet) ?? `${laid.title.replace(/[\\/:*?"<>|.]/g, ' ').trim().slice(0, 40)} ${laid.sheet}`)
  return laid
}

/** A sheet the person rebuilt comes as it was drawn, and one from somebody else as it was saved, so a value ComfyUI does not take still stands in its fields. */
function putRight(mark) {
  const wrong = (facts()?.brought ?? []).flatMap(({ was, now }) => Object.keys(now).map(name => [name, was[name], now[name]])).filter(([name, was, now]) => was !== now && fields(name).length && valueOf(name) === was)
  if (!wrong.length) return
  const now = Object.fromEntries(wrong.map(([name, , now]) => [name, now]))
  notByHand(() => quietly(() => {
    mark.settings = { ...mark.settings, ...now }
    mark.brought = { ...mark.brought, ...now }
    put(now)
  }))
}

/** What did not stand on the sheet like this, in the words of the page, as long as nobody turned it since: `{ say, line }`, the line as the ruler has it. */
export const broughtHere = () => (facts()?.brought ?? []).filter(({ now }) => Object.entries(now).every(([name, value]) => !fields(name).length || String(valueOf(name)) === String(value)))

const tabOf = sheet => app.extensionManager.workflow.openWorkflows.find(tab => tab.activeState?.extra?.underlight?.sheet === sheet || tab.path.endsWith(` ${sheet}.json`))

/** What stands on a sheet when the person has turned nothing. */
const free = () => facts()?.free ?? current()?.free ?? current()?.settings ?? {}

/** A file somebody was given, or one whose sheet is gone from this desk. What its card and its model can do is known all the same. */
async function fromElsewhere(mark) {
  const laid = await ask('lay_sheet', { sheet: mark.sheet || 'new', empty_for: mark.card, model: mark.choice, standing: mark.settings })
  const settings = Object.assign({}, mark.settings, ...laid.brought.map(({ now }) => now))
  laid.document.extra.underlight = { ...laid.document.extra.underlight, settings, shown: mark.shown, idea: mark.idea }
  return { ...laid, words: widget('prompt')?.widget.value ?? '', free: settings, touched: [], as_drawn: Boolean(mark.shown) }
}

/** Called whenever a document of ours has been put on the canvas. */
export async function dress() {
  const mark = current()
  if (mark.card && !facts()) await (mark.version ? ask('lay_sheet', { sheet: mark.sheet, version: mark.version }).catch(() => fromElsewhere(mark)) : fromElsewhere(mark)).then(laid => laidOut.set(nameOf(mark), laid)).catch(() => {})
  if (current() !== mark) return
  addChoices(mark)
  putRight(mark)
  showPicture(mark.shown)
  refresh()
}

function addChoices(mark) {
  const laid = facts(), place = widget('seed')?.node ?? hosts().at(-2)
  if (!laid || !place || place.widgets?.some(each => each.name === 'underlight_give_back')) return
  const choose = (name, label, chosen, options, change) => {
    const added = place.addWidget('combo', name, chosen, value => change(value), { values: Object.keys(options), getOptionLabel: id => options[id] ?? id, serialize: false })
    added.label = label
    added.serialize = false
    return added
  }
  for (const [id, options] of Object.entries(laid.called ?? {})) {
    const its = widget(id)?.widget
    if (its) its.options = { ...its.options, getOptionLabel: word => options[word] ?? word }
  }
  const names = options => Object.fromEntries(Object.entries(options).map(([id, { name }]) => [id, name]))
  const kind = `card.${mark.card}.kind`
  if (laid.kinds.length > 1) choose('underlight_kind', say(kind) === kind ? say('cards.dial.model') : say(kind), mark.choice, Object.fromEntries(laid.kinds.map(kind => [kind.id, kind.name])), model => lay({ model }))
  for (const { id, name, options } of laid.presets) {
    const own = widget(id)?.widget
    if (own) own.options = { ...own.options, getOptionLabel: option => options[option]?.name ?? option }
    else if (Object.values(options).every(({ values }) => Object.keys(values).every(widget))) choose(`underlight_${id}`, name, '', names(options), option => option && put(options[option].values))
  }
  const back = place.addWidget('button', 'underlight_give_back', '', () => giveBack(), { serialize: false })
  back.label = say('cards.give_back_all')
  back.serialize = false
}

/** Turn dials from outside, as if the person had. */
export function put(settings) {
  for (const [name, value] of Object.entries(settings)) {
    for (const its of fields(name)) its.value = wordFor(name, value)
  }
  app.canvas.setDirty(true, true)
  refresh()
}

/** Which word stands for the numbers that are set now, if one does. */
function showPresets(settings) {
  for (const { id, options } of facts()?.presets ?? []) {
    const its = hosts().flatMap(node => node.widgets ?? []).find(each => each.name === `underlight_${id}`)
    const stands = Object.entries(options).find(([, { values }]) => Object.entries(values).every(([name, value]) => settings[name] === value))?.[0] ?? ''
    if (its && its.value !== stands) its.value = stands
  }
}

/** What the person set goes back to what it was before, one name or everything, and an AI may turn it again. */
export async function giveBack(names = []) {
  const mark = current()
  if (!facts()) return
  const sizes = ['width', 'height'], all = names.some(name => sizes.includes(name)) ? [...names, ...sizes] : names
  if (mark.version) await ask('give_back', { sheet: mark.sheet, settings: names })
  if (mark.version) return readAgain()
  await letGo(name => !all.length || all.includes(name))
}

/** A sheet that no picture lies on yet is known to nobody else. */
async function letGo(wanted) {
  const laid = facts(), mark = current()
  const now = await ask('lay_sheet', { sheet: mark.sheet || 'new', version: mark.version, empty_for: mark.card, model: mark.choice })
  if (current() !== mark) return
  laid.touched = laid.touched.filter(name => name === 'prompt' || !wanted(name))
  laid.free = now.free
  quietly(() => { mark.free = now.free })
  put(Object.fromEntries(onSheet().filter(name => name !== 'seed' && wanted(name)).map(name => [name, now.free[name]])))
}

/** What the person holds on this sheet, with its values. */
export function byHand() {
  const { settings } = values(), was = free()
  return Object.fromEntries(onSheet().filter(name => facts()?.touched.includes(name) || was[name] !== settings[name]).map(name => [name, settings[name]]))
}

/** Another model starts from its own values. Only what the person holds goes along. */
export async function lay({ model, settings = {} }) {
  const now = values(), mark = current()
  if (mark.version) return turn({ model: model ?? now.model })
  await open(mark.sheet || 'new', mark.version, { empty_for: mark.card, model: model ?? now.model, words: now.words, settings: { ...byHand(), ...settings } })
}

/** Yellow stands on what the person changed, and the slip for an answer goes with the words it was asked for. */
export function refresh() {
  const mark = current(), laid = facts()
  if (!mark) return closeSlip(), markYellow([])
  const now = values(), was = free()
  const wrote = laid && now.words !== laid.words
  const turned = onSheet().filter(name => name !== 'seed' && was[name] !== now.settings[name])
  const yellow = new Set([...(laid?.touched ?? []), ...(wrote ? ['prompt'] : []), ...turned])
  const names = { model: 'underlight_kind' }
  showPresets(now.settings)
  const back = hosts().flatMap(node => node.widgets ?? []).find(each => each.name === 'underlight_give_back')
  if (back) back.disabled = !turned.length && !laid?.touched.some(name => name !== 'prompt')
  markYellow([...yellow].map(name => widget(names[name] ?? name)).filter(Boolean).map(({ node, widget }) => [node.id, widget.name]))
  if (now.words !== asked) closeSlip()
}

let asked = null
/** The letter for an AI and a place for its answer, open until the words are others. */
export async function askAi() {
  asked = values().words
  showSlip(say('words.better'), [])
  note.firstChild.textContent = await copyLetter()
}

/** It was to become a picture and did not. */
export const isBroken = version => ['failed', 'stopped'].includes(version?.state)

/** Whether words and settings are still those the sheet was laid with. */
export function unchanged() {
  const now = values(), laid = facts()
  return Boolean(laid?.as_drawn) && now.words === laid.words && JSON.stringify(now.settings) === JSON.stringify(laid.document.extra.underlight.settings)
}

/** A finished sheet run again without a change would only give the same picture back, so it gets another try. */
export function beforeRun() {
  if (unchanged() && !isBroken(facts()) && facts().document.extra.underlight.shown && !facts().touched.includes('seed')) anotherSeed()
}

/** Another picture of the same, also where the person holds the number of this one. */
export function anotherSeed() {
  const its = fields('seed'), seed = Math.floor(Math.random() * 2 ** 48)
  if (its.length) notByHand(() => quietly(() => its.forEach(field => { field.value = seed })))
}
