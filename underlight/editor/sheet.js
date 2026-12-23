import { app } from '/scripts/app.js'
import { ask, say } from './hub.js'
import { showPicture } from './moment.js'
import { closeSlip, copyLetter, showSlip } from './slip.js'
import { markOf, quietly } from './table.js'
import { markYellow } from './yellow.js'

const NOT_LATIN = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]/
const LETTERING = /["“「『].*?["”」』]/gs
const laidOut = new Map()

export const current = () => markOf(app.graph)

const root = () => app.graph.rootGraph ?? app.graph
const hosts = () => root().nodes.filter(node => node.properties?.underlight)
export const facts = () => laidOut.get(`${current()?.sheet} ${current()?.version}`)

/** The field a person changes, by the name the recipe gives it. A card of one part shows the part's own field. */
export function widget(name) {
  const [part, field] = current()?.recipe.bind?.[name]?.[0].split('.') ?? []
  for (const node of hosts()) {
    const found = node.widgets?.find(each => each.name === name || (each.name === field && node.properties.underlight === part))
    if (found) return { node, widget: found }
  }
}

/** The settings that stand on the sheet as fields. A sheet from before the dials has words for them instead. */
const onSheet = () => [...(facts()?.dials ?? []), 'shape', 'how_much', 'seed'].filter(name => widget(name))

function values() {
  const settings = { ...current().settings }
  for (const name of onSheet()) settings[name] = widget(name).widget.value
  return { words: widget('prompt')?.widget.value ?? '', model: current().choice, settings }
}

/** Lay a version of a sheet into the editor, in the tab that is open. */
export async function open(sheet, version = '', changes = {}) {
  const laid = await ask('lay_sheet', { sheet, version, ...changes })
  laidOut.set(`${laid.sheet} ${laid.version}`, laid)
  await app.loadGraphData(laid.document, true, true, tabOf(laid.sheet) ?? `${laid.title.replace(/[\\/:*?"<>|.]/g, ' ').trim().slice(0, 40)} ${laid.sheet}`)
  return laid
}

const tabOf = sheet => app.extensionManager.workflow.openWorkflows.find(tab => tab.activeState?.extra?.underlight?.sheet === sheet || tab.path.endsWith(` ${sheet}.json`))

/** What stands on a sheet when the person has turned nothing. */
const free = () => facts()?.free ?? current()?.free ?? current()?.settings ?? {}

/** A file somebody was given, or one whose sheet is gone from this desk. What its card and its model can do is known all the same. */
async function fromElsewhere(mark) {
  const laid = await ask('lay_sheet', { sheet: mark.sheet, empty_for: mark.card, model: mark.choice })
  laid.document.extra.underlight = { ...laid.document.extra.underlight, settings: mark.settings, shown: mark.shown }
  return { ...laid, words: widget('prompt')?.widget.value ?? '', free: mark.settings, touched: [], as_drawn: Boolean(mark.shown) }
}

/** Called whenever a document of ours has been put on the canvas. */
export async function dress() {
  const mark = current()
  if (!facts()) await ask('lay_sheet', { sheet: mark.sheet, version: mark.version }).catch(() => fromElsewhere(mark)).then(laid => laidOut.set(`${mark.sheet} ${mark.version}`, laid)).catch(() => {})
  if (current() !== mark) return
  addChoices(mark)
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
  const names = options => Object.fromEntries(Object.entries(options).map(([id, { name }]) => [id, name]))
  if (laid.kinds.length > 1) choose('underlight_kind', say(`card.${mark.card}.kind`), mark.choice, Object.fromEntries(laid.kinds.map(kind => [kind.id, kind.name])), model => lay({ model }))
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
    const its = widget(name)?.widget
    if (its) its.value = value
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
  await letGo(name => !all.length || all.includes(name))
}

/** The desk knows by now what the person let go of; the fields follow. */
async function letGo(wanted) {
  const laid = facts(), mark = current()
  const now = await ask('lay_sheet', { sheet: mark.sheet, version: mark.version, model: mark.choice })
  if (current() !== mark) return
  laid.touched = laid.touched.filter(name => name === 'prompt' || !wanted(name))
  laid.free = now.free
  quietly(() => { mark.free = now.free })
  put(Object.fromEntries(onSheet().filter(name => name !== 'seed' && wanted(name)).map(name => [name, now.free[name]])))
}

/** Another model starts from its own values. Only what the person holds goes along. */
async function lay({ model, settings = {} }) {
  const now = values(), mark = current(), was = free()
  const mine = onSheet().filter(name => facts()?.touched.includes(name) || was[name] !== now.settings[name])
  await open(mark.sheet, mark.version, { model: model ?? now.model, words: now.words, settings: { ...Object.fromEntries(mine.map(name => [name, now.settings[name]])), ...settings } })
}

/** Yellow stands on what the person changed, and a slip on words the model cannot read. */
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
  unreadable() ? askForReader() : closeSlip()
}

export function unreadable() {
  const kind = facts()?.kinds.find(each => each.id === current()?.choice)
  return Boolean(kind?.reads.length) && NOT_LATIN.test(values().words.replace(LETTERING, ''))
}

function askForReader() {
  const { kinds } = facts(), mark = current()
  const reader = kinds.find(kind => !kind.reads.length)
  showSlip(say('trouble.words_not_read', { model: kinds.find(kind => kind.id === mark.choice).name }), [
    [say('trouble.words_not_read.write_letter'), copyLetter],
    ...(reader ? [[say('trouble.words_not_read.make'), () => lay({ model: reader.id })]] : []),
  ])
}

/** Whether words and settings are still those the sheet was laid with. */
export function unchanged() {
  const now = values(), laid = facts()
  return Boolean(laid?.as_drawn) && now.words === laid.words && JSON.stringify(now.settings) === JSON.stringify(laid.document.extra.underlight.settings)
}

/** A finished sheet run again without a change would only give the same picture back, so it gets another try. */
export function beforeRun() {
  const its = widget('seed'), laid = facts()
  if (its && unchanged() && laid.document.extra.underlight.shown && !laid.touched.includes('seed')) quietly(() => { its.widget.value = Math.floor(Math.random() * 2 ** 48) })
}

/** The sheet changed on the server: drawn from here, from the page or from a chat. */
export async function follow(paper) {
  const mark = current()
  if (!mark || paper.id !== mark.sheet) return
  const top = paper.versions.find(version => version.id === paper.now)
  if (!top) return
  if (top.id !== mark.version) {
    const now = values()
    const mine = top.prompt === now.words && top.choice === now.model && facts() && onSheet().every(name => name === 'seed' || !(name in top.settings) || top.settings[name] === now.settings[name])
    const untouched = !facts() || now.words === facts().words
    if (!mine && untouched) return open(paper.id, top.id)
    if (!mine) return
    const laid = await ask('lay_sheet', { sheet: paper.id, version: top.id })
    if (current() !== mark) return
    quietly(() => { delete mark.free; Object.assign(mark, laid.document.extra.underlight) })
    laidOut.set(`${mark.sheet} ${mark.version}`, laid)
    refresh()
  } else {
    const was = free(), laid = facts()
    if (laid && JSON.stringify(laid.held) !== JSON.stringify(top.touched)) {
      laid.held = top.touched
      await letGo(name => !top.touched.includes(name) && (name === 'model' ? mark.choice === top.choice : widget(name)?.widget.value === was[name]))
    }
  }
  if (top.state === 'done' && top.picture && current().shown?.filename !== top.picture.split('/').pop()) {
    const [filename, ...folders] = top.picture.split('/').reverse()
    quietly(() => { current().shown = { filename, subfolder: folders.reverse().join('/'), type: 'output' } })
    const laid = facts()
    if (laid) laid.document.extra.underlight.shown = current().shown
    showPicture(current().shown)
  }
}
