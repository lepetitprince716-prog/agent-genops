// Opens workflows in ComfyUI's own editor and writes down what the page shows. Used by ruler.py. Nothing is written to the server.
import { createRequire } from 'node:module'
import { readFileSync, writeFileSync } from 'node:fs'
import { basename } from 'node:path'
import { reader } from './reader.mjs'

/** What a sheet asks and nobody's files are changed by. */
const READS = /^\/underlight\/do\/(lay_again|what_is_missing|read_sheet)$/

const plan = JSON.parse(readFileSync(process.argv[2], 'utf8'))
const puppeteer = createRequire(`${plan.puppeteer}/package.json`)('puppeteer-core')
const wait = milliseconds => new Promise(done => setTimeout(done, milliseconds))
const read = file => JSON.parse(readFileSync(file, 'utf8'))

const browser = await puppeteer.launch({
  executablePath: plan.chrome, headless: true, userDataDir: plan.profile, protocolTimeout: 240000,
  args: ['--hide-scrollbars', '--force-color-profile=srgb', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'],
})

const settings = {
  'Comfy.TutorialCompleted': true, 'Comfy.VueNodes.Enabled': true, 'Comfy.Workflow.Persist': false, 'Comfy.Locale': plan.language,
  ...(plan.skin ? { 'Underlight.Skin': plan.skin } : {}),
}

/** `plain`: without the pack's own scripts, to see what the file alone would run. */
async function editor(job, plain) {
  const page = await browser.newPage()
  await page.setViewport({ width: plan.width, height: plan.height, deviceScaleFactor: 1 })
  await page.evaluateOnNewDocument(reader)
  await page.setRequestInterception(true)
  page.on('request', request => {
    const url = new URL(request.url()), path = url.pathname.replace(/^\/api\//, '/')
    const json = body => request.respond({ status: 200, contentType: 'application/json', body })
    if (url.protocol.startsWith('http') && url.origin !== new URL(plan.url).origin) return request.abort()
    if (path === '/settings') return json(request.method() === 'GET' ? JSON.stringify(settings) : '{}')
    if (path === '/underlight/do/lay_sheet' && job.answer) return json(readFileSync(job.answer))
    if (path === '/underlight/do/knobs_of' && request.method() === 'POST') return request.continue({ postData: JSON.stringify({ ...JSON.parse(request.postData()), sheet: '' }) })
    if (request.method() !== 'GET' && !READS.test(path)) return json('{}')
    if (path === '/view') {
      const file = job.files[basename(url.searchParams.get('filename') ?? '')] ?? plan.picture
      if (file) return request.respond({ status: 200, contentType: 'image/png', body: readFileSync(file) })
    }
    if (path === '/object_info') return json(readFileSync(job.definitions))
    if (plain && path.includes('/extensions/underlight')) return request.respond({ status: 200, contentType: 'text/javascript', body: '' })
    request.continue()
  })
  await page.goto(job.answer && !plain ? `${plan.url}/?underlight=${job.sheet}` : plan.url, { waitUntil: 'load', timeout: 90000 })
  await page.waitForFunction(() => window.app?.graph && window.app.extensionManager?.workflow?.activeWorkflow, { timeout: 90000 })
  return page
}

/** Resolves when nothing has moved for a second, and tells when the last thing did. */
const still = page => page.evaluate(() => window.ruler.still())

async function open(page, job, plain) {
  if (job.answer && !plain) {
    await page.waitForFunction(() => window.app.graph.extra?.underlight && window.app.graph._nodes.length, { timeout: 60000 })
    const last = await still(page)
    return last - await page.evaluate(() => performance.getEntriesByType('resource').find(entry => entry.name.includes('/lay_sheet')).startTime)
  }
  await wait(2500)
  await page.keyboard.press('Escape')
  const began = await page.evaluate((document, name) => {
    const now = performance.now()
    return window.app.loadGraphData(document, true, true, name).then(() => now)
  }, read(job.document), job.name)
  return await still(page) - began
}

const run = page => page.evaluate(async () => (await window.app.graphToPrompt()).output)
/** ComfyUI looks for changes at the next click; this is what that click would find, and where in the file. */
const marks = page => page.evaluate(() => {
  const its = window.app.extensionManager.workflow.activeWorkflow, before = its.isModified, tracker = its.changeTracker
  tracker.captureCanvasState()
  const where = []
  const compare = (one, other, path) => {
    if (where.length === 40 || path === 'extra.ds' || JSON.stringify(one) === JSON.stringify(other)) return
    if (!one || !other || typeof one !== 'object' || typeof other !== 'object') return where.push(`${path}: ${JSON.stringify(one)?.slice(0, 60)} became ${JSON.stringify(other)?.slice(0, 60)}`)
    for (const key of new Set([...Object.keys(one), ...Object.keys(other)])) compare(one[key], other[key], path ? `${path}.${key}` : key)
  }
  compare(tracker.initialState, tracker.activeState, '')
  return { changed: before || its.isModified, undo: tracker.undoQueue.length, where }
})

/** Words outside the window, or under something, are brought to the middle one after another, so that their ground can be seen. */
async function level(page, name) {
  await still(page)
  const picture = `${plan.out}/${name}.png`, shots = [picture]
  const found = await page.evaluate(() => window.ruler.level())
  await page.screenshot({ path: picture })
  for (let round = 0; round < 25; round++) {
    const more = await page.evaluate(shot => window.ruler.bring(shot), shots.length)
    if (!more) break
    const shot = `${plan.shots}/${name}.${shots.length}.png`
    await page.screenshot({ path: shot })
    shots.push(shot)
  }
  found.texts = await page.evaluate(() => window.ruler.done())
  found.lines = await page.evaluate(() => window.ruler.lines())
  return { name, ...found, shots }
}

async function levels(page, name, seen) {
  const found = [await level(page, name)]
  for (const { id, title } of await page.evaluate(() => window.ruler.hosts())) {
    const inner = await page.evaluate((id, seen) => window.ruler.enter(id, seen), id, seen)
    if (!inner) continue
    seen.push(inner)
    const slug = title.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-').replace(/^-|-$/g, '') || id
    found.push(...await levels(page, `${name}.${slug}`, seen))
    await page.evaluate(() => window.ruler.leave())
    await still(page)
  }
  return found
}

for (const job of plan.jobs) {
  const bare = await editor(job, true)
  await open(bare, job, true)
  const before = await run(bare)
  await bare.close()
  const page = await editor(job, false)
  page.on('pageerror', error => said.push(String(error).slice(0, 300)))
  const said = [], milliseconds = await open(page, job, false)
  const opened = await marks(page), now = await run(page)
  if (plan.picture && !job.answer) await page.evaluate(() => window.ruler.finish())
  const seen = await levels(page, job.name, [])
  writeFileSync(job.found, JSON.stringify({ milliseconds, opened, before, now, levels: seen, after: await marks(page), later: await run(page), said }))
  await page.close()
}
await browser.close()
