// The editor's own sheet.js, live.js and table.js, each time with a sheet of its own, on as little of ComfyUI's page as they need.
// node test_doors.mjs <folder with editor/ and page/> < sheets.json > what stands in the fields after they were opened, turned and queued
import { cpSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const [from] = process.argv.slice(2), RESTS = 1100
const element = () => ({ dataset: {}, toggleAttribute() {} })
const silent = { addEventListener() {}, removeEventListener() {}, dispatchEvent() {}, dispatchCustomEvent() {} }
Object.assign(globalThis, {
  ...silent, window: globalThis,
  document: { ...silent, hidden: false, activeElement: null, hasFocus: () => true, documentElement: element(), querySelector: () => null, querySelectorAll: () => [] },
})
const { rest } = await import(pathToFileURL(join(from, 'pretended_clock.mjs')))
const beats = [], beat = globalThis.setInterval
globalThis.setInterval = (...given) => { const its = beat(...given); beats.push(its); return its }

const STAND_INS = {
  'package.json': '{"type": "module"}',
  'app.js': 'export const app = { canvas: { setDirty() {} }, extensionManager: { workflow: { openWorkflows: [] } } }',
  'api.js': 'export const api = { addEventListener() {}, dispatchEvent() {}, dispatchCustomEvent() {} }',
  'hub.js': 'export const door = {}, hear = act => { door.hears = act }, say = key => key\nexport const ask = async (name, given) => door.answers(name, given)',
  'moment.js': 'export const showPicture = () => {}',
  'slip.js': 'export const closeSlip = () => {}, copyLetter = () => {}, showSlip = () => {}, note = {}',
  'yellow.js': 'export const yellow = []\nexport const markYellow = marks => { yellow.splice(0, 9, ...marks.map(([, name]) => name)) }'
}

/** The graphs of ComfyUI's editor, as far as a script asks them for nodes and fields. */
function built(level, root = null) {
  const graph = { subgraphs: new Map(), outputs: [], links: new Map() }
  graph.rootGraph = root ?? graph
  graph.nodes = level.map(({ inside, ...node }) => ({
    ...node, graph, properties: { underlight: node.name }, ...inside && { subgraph: built(inside, graph.rootGraph) },
    addWidget(type, name, value, callback) { const its = { type, name, value, callback }; this.widgets.push(its); return its }
  }))
  graph.getNodeById = id => graph.nodes.find(node => String(node.id) === String(id))
  return graph
}

const stands = (graph, at = []) => graph.nodes.flatMap(node => [
  ...node.widgets.filter(({ place }) => place !== undefined).map(({ place, value }) => ({ at: [...at, node.id], place, value })),
  ...node.subgraph ? stands(node.subgraph, [...at, node.id]) : []
])

async function visited({ level, laid, sheet, turns, by }, number) {
  const folder = join(from, String(number))
  mkdirSync(folder)
  for (const [name, code] of Object.entries(STAND_INS)) writeFileSync(join(folder, name), code)
  for (const file of ['editor/sheet.js', 'editor/live.js', 'editor/lamps.js', 'editor/table.js', 'page/hands.js']) {
    const name = file.split('/')[1]
    cpSync(join(from, file), join(folder, name))
    writeFileSync(join(folder, name), readFileSync(join(folder, name), 'utf8').replaceAll('/scripts/', './').replaceAll('/underlight/page/', './'))
  }
  const its = name => import(pathToFileURL(join(folder, name)))
  const [{ app }, { door }, { yellow }, { tell }, desk, live] = await Promise.all(['app.js', 'hub.js', 'yellow.js', 'table.js', 'sheet.js', 'live.js'].map(its))
  const told = []
  let turned = {}, count = sheet.turns
  door.answers = async (name, given) => {
    if (name === 'lay_sheet') return laid
    if (name === 'read_sheet') return sheet
    if (name !== 'turn_by_hand') throw new Error(`nobody asked for ${name}`)
    told.push(given.settings)
    for (const [setting, to] of Object.entries(given.settings)) turned[setting] = { to, was: null, by: 'person', why: '', held: true }
    return { sheet: sheet.id, version: laid.version, turned: { ...turned }, outside: null, turns: ++count }
  }
  const graph = app.graph = app.canvas.graph = built(level)
  graph.extra = laid.document.extra
  graph.serialize = () => ({})
  desk.keep(laid)
  await desk.dress()
  await tell('open')
  await rest(RESTS)
  await live.follow(sheet)
  await rest(RESTS)
  const opened = { stands: stands(graph), told: [...told], yellow: [...yellow] }
  if (by !== 'person') {
    const said = Object.fromEntries(Object.entries(turns).map(([name, to]) => [name, { to, was: null, by, why: '', held: false }]))
    await live.follow({ ...sheet, turns: ++count, versions: sheet.versions.map(version => version.id === sheet.now ? { ...version, turned: said } : version) })
    await rest(RESTS)
    return { opened, stands: stands(graph), told }
  }
  for (const [name, value] of Object.entries(turns)) for (const field of desk.fields(name)) field.value = value
  if (Object.keys(turns).length) await rest(RESTS)
  desk.beforeRun()
  return { opened, stands: stands(graph), told }
}

const found = []
for (const [number, one] of JSON.parse(readFileSync(0, 'utf8')).entries()) {
  found.push(await visited(one, number))
  beats.splice(0).forEach(clearInterval)
}
process.stdout.write(JSON.stringify(found), () => process.exit())
