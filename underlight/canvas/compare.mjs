// Opens documents in ComfyUI's own editor and writes down what it would run. Used by compare.py. Nothing is written to the server.
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync } from 'node:fs'

const plan = JSON.parse(readFileSync(process.argv[2], 'utf8'))
const puppeteer = createRequire(`${plan.puppeteer}/package.json`)('puppeteer-core')
const definitions = plan.definitions && readFileSync(plan.definitions)
const browser = await puppeteer.launch({
  executablePath: plan.chrome, headless: true, userDataDir: plan.profile,
  args: ['--hide-scrollbars', '--force-color-profile=srgb', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
})

const settings = look => ({
  'Comfy.TutorialCompleted': true, 'Comfy.VueNodes.Enabled': look.renderer !== 'old', 'Comfy.Minimap.Visible': false, 'Comfy.Graph.CanvasInfo': false,
  'Comfy.Locale': look.language ?? 'en', 'Comfy.Workflow.ShowMissingModelsWarning': false, 'Comfy.Workflow.ShowMissingNodesWarning': false, ...(look.skin ? { 'Underlight.Skin': look.skin } : {}),
})

async function editor(look) {
  const page = await browser.newPage()
  await page.setViewport({ width: look.width ?? 1680, height: look.height ?? 960, deviceScaleFactor: 1 })
  await page.setRequestInterception(true)
  page.on('request', request => {
    const url = new URL(request.url())
    const answer = body => request.respond({ status: 200, contentType: 'application/json', body })
    if (url.protocol.startsWith('http') && url.origin !== new URL(plan.url).origin) return request.abort()
    if (request.method() !== 'GET' && !/^(\/api)?\/underlight\/do\/lay_again$/.test(url.pathname)) return answer('{}')
    if (definitions && /^(\/api)?\/object_info$/.test(url.pathname)) return answer(definitions)
    if (/^(\/api)?\/settings$/.test(url.pathname)) return answer(JSON.stringify(settings(look)))
    if (look.plain && url.pathname.includes('/extensions/underlight')) return request.respond({ status: 200, contentType: 'text/javascript', body: '' })
    request.continue()
  })
  page.on('pageerror', error => page.said?.push(`error: ${String(error).slice(0, 300)}`))
  page.on('console', message => ['error', 'warn'].includes(message.type()) && page.said?.push(message.text().slice(0, 300)))
  await page.goto(plan.url, { waitUntil: 'load', timeout: 60000 })
  await page.waitForFunction(() => window.app?.graph && window.app?.extensionManager, { timeout: 60000 })
  await new Promise(done => setTimeout(done, 3000))
  await page.keyboard.press('Escape')
  return page
}

const open = async (document, job) => {
  const app = window.app, tabs = app.extensionManager.workflow
  const wait = milliseconds => new Promise(done => setTimeout(done, milliseconds))
  await app.loadGraphData(document, true, true, job.name)
  await wait(job.wait ?? 1200)
  for (const tab of [...tabs.openWorkflows]) if (tab !== tabs.activeWorkflow) await tabs.closeWorkflow?.(tab, { warnIfUnsaved: false })
  const found = { red: app.graph._nodes.filter(node => node.has_errors).map(node => node.type) }
  if (job.act) found.act = await new Function('app', `return (async () => { ${job.act} })()`)(app)
  const run = await app.graphToPrompt()
  found.prompt = run.output
  found.saved = run.workflow
  const reach = path => path.reduce(({ graph }, id) => { const node = graph.getNodeById(id); return { graph: node.subgraph, node } }, { graph: app.graph })
  const turn = ({ at, name, value }) => {
    const { node } = reach(at), its = node.widgets?.find(each => each.name === name)
    if (!its) throw new Error(`${node.type} ${at.join(':')} has no field ${name}, only ${node.widgets?.map(each => each.name)}`)
    its.value = value
    its.callback?.(value, app.canvas, node)
  }
  found.turned = []
  for (const each of job.turns ?? []) {
    turn(each)
    found.turned.push((await app.graphToPrompt()).output)
  }
  if (job.turns) {
    await app.loadGraphData(JSON.parse(JSON.stringify(app.graph.serialize())), true, true, `${job.name} again`)
    await wait(job.wait ?? 1200)
    const again = await app.graphToPrompt()
    found.again = { prompt: again.output, saved: again.workflow }
  }
  for (const depth of (job.inside ?? []).keys()) {
    const { graph, node } = reach(job.inside.slice(0, depth + 1))
    app.canvas.openSubgraph(graph, node)
    await wait(1200)
  }
  const { ds, canvas, graph } = app.canvas, frame = canvas.getBoundingClientRect()
  const boxes = graph._nodes.map(node => [node.pos[0], node.pos[1] - 40, node.pos[0] + node.size[0], node.pos[1] + node.size[1]])
  for (const [end, more] of [[graph.inputNode, 160], [graph.outputNode, 0]]) if (end) boxes.push([end.pos[0] - more, end.pos[1], end.pos[0] + end.size[0], end.pos[1] + end.size[1]])
  const [left, top] = [0, 1].map(side => Math.min(...boxes.map(box => box[side])))
  const [right, bottom] = [2, 3].map(side => Math.max(...boxes.map(box => box[side])))
  const free = { x: 80, y: 100, width: frame.width - 110, height: frame.height - 150 }
  ds.scale = Math.min(free.width / (right - left), free.height / (bottom - top), 1.2)
  ds.offset = [(free.x + (free.width - (right - left) * ds.scale) / 2) / ds.scale - left, (free.y + (free.height - (bottom - top) * ds.scale) / 2) / ds.scale - top]
  app.canvas.setDirty(true, true)
  await wait(900)
  found.panels = [graph.inputNode, graph.outputNode].filter(Boolean).map(each => [...each.pos, ...each.size].map(Math.round))
  found.sizes = graph._nodes.map(node => {
    const drawn = window.document.querySelector(`[data-node-id="${node.id}"]`)?.getBoundingClientRect()
    return { id: node.id, title: node.title, pos: [...node.pos].map(Math.round), size: [...node.size].map(Math.round), drawn: drawn && [drawn.width, drawn.height].map(length => Math.round(length / ds.scale)), box: drawn && [drawn.left, drawn.top, drawn.right, drawn.bottom] }
  })
  const drawn = found.sizes.filter(node => node.box)
  found.overlaps = drawn.flatMap((one, index) => drawn.slice(index + 1)
    .filter(other => one.box[0] < other.box[2] && other.box[0] < one.box[2] && one.box[1] < other.box[3] && other.box[1] < one.box[3])
    .map(other => `${one.title} covers ${other.title}`))
  return found
}

const pages = new Map()
for (const job of plan.jobs) {
  const key = JSON.stringify(job.look ?? {})
  if (!pages.has(key)) pages.set(key, await editor(job.look ?? {}))
  const page = pages.get(key)
  await page.bringToFront()
  page.said = []
  const found = await page.evaluate(open, JSON.parse(readFileSync(job.document, 'utf8')), job)
  if (job.picture) await page.screenshot({ path: job.picture })
  writeFileSync(job.found, JSON.stringify({ ...found, said: [...new Set(page.said)] }, null, 1))
}
await browser.close()
