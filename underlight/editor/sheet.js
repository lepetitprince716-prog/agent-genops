import { app } from '/scripts/app.js'
import { ask, say } from './hub.js'
import { closeSlip, showSlip } from './slip.js'
import { markYellow } from './yellow.js'

const NOT_LATIN = /[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]/
const LETTERING = /["“「『].*?["”」』]/gs
const laidOut = new Map()

export const markOf = graph => (graph?.rootGraph ?? graph)?.extra?.underlight
export const current = () => markOf(app.graph)

const root = () => app.graph.rootGraph ?? app.graph
const hosts = () => root().nodes.filter(node => node.properties?.underlight)
const idOf = part => Object.entries(current()?.parts ?? {}).find(([, name]) => name === part)?.[0]
const facts = () => laidOut.get(`${current()?.sheet} ${current()?.version}`)

/** The field a person changes, by the name the recipe gives it. A card of one part shows the part's own field. */
function widget(name) {
  const [part, field] = current()?.recipe.bind?.[name]?.[0].split('.') ?? []
  for (const node of hosts()) {
    const found = node.widgets?.find(each => each.name === name || (each.name === field && node.properties.underlight === part))
    if (found) return { node, widget: found }
  }
}

function values() {
  const settings = { ...current().settings }
  for (const name of ['shape', 'seed']) if (widget(name)) settings[name] = widget(name).widget.value
  return { words: widget('prompt')?.widget.value ?? '', model: current().choice, settings }
}

/** Lay a version of a sheet into the editor, in the tab that is open. */
export async function open(sheet, version = '', changes = {}) {
  const laid = await ask('lay_sheet', { sheet, version, ...changes })
  laidOut.set(`${laid.sheet} ${laid.version}`, laid)
  await app.loadGraphData(laid.document, true, true, tabOf(laid.sheet) ?? `${laid.title.replace(/[\\/:*?"<>|.]/g, ' ').trim().slice(0, 40)} ${laid.sheet}`)
  fit()
  return laid
}

const tabOf = sheet => app.extensionManager.workflow.openWorkflows.find(tab => tab.activeState?.extra?.underlight?.sheet === sheet)

/** Called whenever a document of ours has been put on the canvas. */
export async function dress() {
  const mark = current()
  if (!facts()) await ask('lay_sheet', { sheet: mark.sheet, version: mark.version }).then(laid => laidOut.set(`${mark.sheet} ${mark.version}`, laid)).catch(() => {})
  if (current() !== mark) return
  addChoices(mark)
  showPicture(mark.shown)
  refresh()
}

function addChoices(mark) {
  const laid = facts(), place = widget('seed')?.node ?? hosts().at(-2)
  if (!laid || !place || place.widgets?.some(each => each.name === 'underlight_kind')) return
  const choose = (name, label, chosen, options, change) => {
    const added = place.addWidget('combo', name, chosen, value => change(value), { values: Object.keys(options), getOptionLabel: id => options[id] ?? id, serialize: false })
    added.label = label
    added.serialize = false
    return added
  }
  if (laid.kinds.length > 1) choose('underlight_kind', say(`card.${mark.card}.kind`), mark.choice, Object.fromEntries(laid.kinds.map(kind => [kind.id, kind.name])), model => lay({ model }))
  if (laid.options.pace && laid.kinds.find(kind => kind.id === mark.choice)?.paces) {
    choose('underlight_pace', say(`card.${mark.card}.pace`), mark.settings.pace, laid.options.pace, pace => lay({ settings: { pace } }))
  }
  for (const [name, options] of Object.entries(laid.options)) {
    const its = widget(name)?.widget
    if (its) its.options = { ...its.options, getOptionLabel: id => options[id] ?? id }
  }
}

async function lay({ model, settings = {} }) {
  const now = values(), mark = current()
  await open(mark.sheet, mark.version, { model: model ?? now.model, words: now.words, settings: { ...now.settings, ...settings } })
}

function showPicture(shown) {
  const id = idOf('save')
  if (shown && id) app.nodeOutputs[id] = { images: [shown] }
}

/** Yellow stands on what the person changed, and a slip on words the model cannot read. */
export function refresh() {
  const mark = current(), laid = facts()
  if (!mark) return markYellow([])
  const now = values(), was = laid?.document.extra.underlight.settings ?? {}
  const wrote = laid && now.words !== laid.words
  const yellow = new Set([...(laid?.touched ?? []), ...(wrote ? ['prompt'] : []), ...(was.shape !== now.settings.shape ? ['shape'] : [])])
  const names = { model: 'underlight_kind', pace: 'underlight_pace' }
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
    [say('trouble.words_not_read.write_letter'), async () => {
      const { letter } = await ask('write_letter', { idea: values().words, card: mark.card, model: mark.choice })
      await navigator.clipboard.writeText(letter)
      return say('editor.letter_copied')
    }],
    ...(reader ? [[say('trouble.words_not_read.make'), () => lay({ model: reader.id })]] : []),
  ])
}

/** A finished sheet run again without a change would only give the same picture back, so it gets another try. */
export function beforeRun() {
  const its = widget('seed'), laid = facts()
  if (!its || !laid) return
  const now = values()
  const same = now.words === laid.words && JSON.stringify(now.settings) === JSON.stringify(laid.document.extra.underlight.settings)
  if (same && laid.document.extra.underlight.shown) its.widget.value = Math.floor(Math.random() * 2 ** 48)
}

/** The sheet changed on the server: drawn from here, from the page or from a chat. */
export async function follow(paper) {
  const mark = current()
  if (!mark || paper.id !== mark.sheet) return
  const top = paper.versions.find(version => version.id === paper.now)
  if (!top) return
  if (top.id !== mark.version) {
    const now = values()
    const mine = top.prompt === now.words && top.choice === now.model && ['shape', 'pace'].every(name => top.settings[name] === now.settings[name])
    const untouched = !facts() || now.words === facts().words
    if (!mine && untouched) return open(paper.id, top.id)
    if (!mine) return
    const laid = await ask('lay_sheet', { sheet: paper.id, version: top.id })
    if (current() !== mark) return
    Object.assign(mark, laid.document.extra.underlight)
    laidOut.set(`${mark.sheet} ${mark.version}`, laid)
    refresh()
  }
  glow(top.state === 'drawing' || top.state === 'waiting')
  if (top.state === 'done' && top.picture && current().shown?.filename !== top.picture.split('/').pop()) {
    const [filename, ...folders] = top.picture.split('/').reverse()
    current().shown = { filename, subfolder: folders.reverse().join('/'), type: 'output' }
    const laid = facts()
    if (laid) laid.document.extra.underlight.shown = current().shown
    showPicture(current().shown)
  }
}

function glow(on) {
  const page = document.documentElement
  if (on) page.dataset.underlightDrawing = widget('seed')?.node.id ?? hosts().at(-2)?.id ?? 1
  else delete page.dataset.underlightDrawing
}

/** All cards in view, a little below the bars at the top. */
export function fit() {
  const { ds, canvas } = app.canvas, nodes = app.graph.nodes
  if (!nodes.length) return
  const left = Math.min(...nodes.map(node => node.pos[0])), top = Math.min(...nodes.map(node => node.pos[1])) - 50
  const right = Math.max(...nodes.map(node => node.pos[0] + node.size[0])), bottom = Math.max(...nodes.map(node => node.pos[1] + node.size[1]))
  const room = canvas.getBoundingClientRect(), side = 90, bars = 110
  ds.scale = Math.min((room.width - 2 * side) / (right - left), (room.height - bars - 40) / (bottom - top), 1.4)
  ds.offset = [(side + (room.width - 2 * side - (right - left) * ds.scale) / 2) / ds.scale - left, (bars + (room.height - bars - 40 - (bottom - top) * ds.scale) / 2) / ds.scale - top]
  app.canvas.setDirty(true, true)
}
