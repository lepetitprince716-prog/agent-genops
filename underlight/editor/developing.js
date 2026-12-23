import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { ask, say } from './hub.js'
import { follow, moment } from './moment.js'
import { own } from './own.js'
import { ruled } from './pencil.js'
import { intoInk, keep } from './stages.js'
import { front, isInner, markOf, sheetAt, sheets, standing } from './table.js'

const page = document.documentElement
const STEP = 250, FADE = 240, KEPT = 20, SAME = .02, PRESSED = 140, ARRIVES = 8000, BLIND = 900, FINE = 640, ROOM = 110
const calm = matchMedia('(prefers-reduced-motion: reduce)')
const worn = () => page.hasAttribute('data-underlight-sheet')

/** What is known of the last run of each file in front: the picture of every step, and what lay on the sheet before. */
const runs = new WeakMap()
function runOf(graph) {
  if (!runs.has(graph)) runs.set(graph, { drawing: false, turn: 0, steps: new Map(), heard: '', was: '', before: undefined, line: null })
  return runs.get(graph)
}

/** The small pictures of the last run of the sheet in front, at most twenty for each node that drew: `Map(path, [{ share, picture }])`, `picture` a Blob. */
export const steps = () => runs.get(front())?.steps ?? new Map()

const papers = new WeakMap()
function paperOn({ node, element }) {
  let its = papers.get(node)
  if (!its) {
    const box = Object.assign(document.createElement('div'), { className: 'ul-developing' })
    box.innerHTML = '<div class="view"><canvas></canvas><canvas></canvas><canvas class="line"></canvas><img class="before" alt="" draggable="false"><div class="run"><svg><path/><path/></svg></div></div>'
    const view = box.firstChild, [one, other, line] = view.children
    papers.set(node, its = { node, box, view, sides: [one, other], line, before: view.querySelector('.before'), run: view.querySelector('.run'), top: 0, due: 0, wanted: null, shape: 0, leaving: 0 })
  }
  Object.assign(its, { element, away: own(node, 'developing', its.box, { over: true }) })
  return its
}

const picturesOf = element => [...element?.querySelectorAll('[data-media-region] img, .image-preview img') ?? []].filter(image => !image.closest('.ul-developing'))
const addressOf = image => image?.dataset.fullSrc ?? image?.src ?? ''
const alike = (one, other) => one && other && Math.abs(one / other - 1) <= SAME

/** Where the picture lies on its sheet, in the sheet's own pixels, measured from the element that lies over it. */
function roomOn({ node, element, box: own }) {
  const from = own.offsetParent.getBoundingClientRect(), zoom = from.width / own.offsetParent.offsetWidth || 1
  const inside = ({ left, top, right, bottom }) => [left - from.left, top - from.top, right - from.left, bottom - from.top].map(at => at / zoom)
  if (!node.subgraph) return inside((picturesOf(element)[0]?.parentElement ?? element.querySelector('.ul-blank') ?? own.offsetParent).getBoundingClientRect())
  const rows = [...element.querySelectorAll('.lg-slot, [data-testid=node-widget]')].filter(row => row.checkVisibility() && row.offsetHeight), foot = element.querySelector('[data-testid=subgraph-enter-button]')
  const top = Math.max(0, ...rows.map(row => inside(row.getBoundingClientRect())[3])) + 12
  return [0, top, own.offsetParent.offsetWidth, foot?.checkVisibility() ? inside(foot.getBoundingClientRect())[1] - 12 : own.offsetParent.offsetHeight]
}

function lay(its, shape) {
  if (!its.box.offsetParent) return false
  const [left, top, right, bottom] = roomOn(its), wide = right - left, high = bottom - top
  if (high < ROOM) return false
  if (shape) its.shape = shape
  const fills = !its.shape || alike(its.shape, wide / high), across = fills ? wide : Math.min(wide, high * its.shape), down = fills ? high : across / its.shape
  const put = ({ style }, x, y, w, h) => Object.assign(style, { left: `${x}px`, top: `${y}px`, width: `${w}px`, height: `${h}px` })
  put(its.box, left, top, wide, high)
  its.box.toggleAttribute('data-covers', Boolean(picturesOf(its.element).length) || isInner(its.node.graph))
  put(its.view, (wide - across) / 2, (high - down) / 2, across, down)
  if (its.across !== across) {
    its.across = across
    const [body, edge] = its.run.querySelectorAll('path'), bends = Math.max(2, Math.round(across / 90)), long = (across - 8) / bends
    body.setAttribute('d', 'M4 6.5' + Array.from({ length: bends }, (_, i) => `c${long / 3} ${i % 2 ? .9 : -.9} ${long * 2 / 3} ${i % 2 ? .9 : -.9} ${long} 0`).join(''))
    edge.setAttribute('d', ruled([1, 6.5], [across - 1, 6.5], { width: 8, seed: 21 }))
  }
  return true
}

const soften = share => calm.matches ? Math.ceil(share * 4 - .001) / 4 : share

/** Early steps are soft and pale, the last one is sharp and full. The blur is worked out here, once for each step, and never while anything moves. */
function paint(its, { image, share }, still = false) {
  const t = soften(share), side = its.sides[its.top ^= 1], under = its.sides[its.top ^ 1], long = FINE / Math.max(image.width, image.height)
  side.width = image.width * long
  side.height = image.height * long
  const brush = side.getContext('2d')
  brush.fillStyle = '#fff'
  brush.fillRect(0, 0, side.width, side.height)
  brush.globalAlpha = .5 + Math.min(1, t * 1.15) * .5
  brush.imageSmoothingQuality = 'high'
  // The small picture is about 150 wide. A blur of half its dots keeps them from being seen when it is this large.
  const blur = Math.max((1 - t) ** 2 * .06 * side.width, long * .5)
  brush.filter = `blur(${blur}px) saturate(${.6 + t * .4}) brightness(${1.2 - t * .2})`
  brush.drawImage(image, -blur, -blur, side.width + 2 * blur, side.height + 2 * blur)
  its.box.dataset.painted = ''
  side.style.zIndex = 2
  under.style.zIndex = 1
  if (!still && !calm.matches) side.animate([{ opacity: 0 }, { opacity: 1 }], STEP)
}

/** Never more than one picture in a quarter of a second. What came in between is left out. */
function hand(its, step) {
  if (calm.matches && its.said === soften(step.share)) return
  its.said = soften(step.share)
  its.wanted = step
  if (its.due) return
  const next = () => {
    its.due = 0
    if (!its.wanted) return
    lay(its, its.wanted.image.width / its.wanted.image.height)
    paint(its, its.wanted)
    its.wanted = null
    its.due = setTimeout(next, STEP)
  }
  next()
}

function appear(its) {
  if (its.leaving) its.leaving = 0
  if (its.box.dataset.shown !== undefined) return
  if (!lay(its)) return
  for (const side of its.sides) side.width = side.width
  delete its.box.dataset.painted
  its.said = null
  its.box.dataset.shown = ''
}

function vanish(its, at = FADE) {
  if (its.box.dataset.shown === undefined) return
  const mine = its.leaving = Symbol()
  its.wanted = null
  delete its.box.dataset.shown
  setTimeout(() => mine === its.leaving && (its.shape = 0), at)
}

function draw(its, share, line) {
  const t = soften(share)
  its.run.style.setProperty('--ul-at', t)
  its.box.toggleAttribute('data-runs', share > 0)
  const fits = line && alike(line.width / line.height, its.shape || its.view.offsetWidth / its.view.offsetHeight)
  if (fits && its.drawnLine !== line) {
    Object.assign(its.line, { width: line.width, height: line.height })
    its.line.getContext('2d').drawImage(line, 0, 0)
    its.drawnLine = line
  }
  its.view.toggleAttribute('data-inked', Boolean(fits))
  its.line.style.opacity = fits ? Math.min(1, Math.max(0, 3 - 3 * t)) : 0
}

const givesOf = all => all.find(({ role, element }) => role === 'gives' && element)
/** Outside a picture grows on the sheet that gives it, inside on the sheet that is drawing it. ComfyUI's own nodes show theirs themselves. */
function placeFor(at) {
  if (!isInner(app.canvas.graph)) return givesOf(sheets())
  const sheet = at ? sheetAt(at) : undefined
  return sheet?.node.subgraph && sheet.element ? sheet : undefined
}

/** A drawing the person gave: nearly white, no colour, some ink. It comes back as ink on nothing. */
async function lineArt() {
  for (const { element, role } of sheets()) {
    const image = role === 'given' && picturesOf(element)[0]
    if (!image) continue
    await image.decode().catch(() => {})
    const long = Math.min(1, 1600 / Math.max(image.naturalWidth, image.naturalHeight)), paper = document.createElement('canvas')
    if (!image.naturalWidth) continue
    Object.assign(paper, { width: image.naturalWidth * long, height: image.naturalHeight * long })
    const brush = paper.getContext('2d', { willReadFrequently: true })
    brush.drawImage(image, 0, 0, paper.width, paper.height)
    const all = brush.getImageData(0, 0, paper.width, paper.height), { data } = all
    if (!intoInk(data)) continue
    brush.putImageData(all, 0, 0)
    return paper
  }
  return null
}

const left = document.createElement('span')
left.className = 'ul-left'
const inWords = seconds => seconds > 90 ? say('editor.minutes_left', { n: Math.ceil(seconds / 60) }) : say('editor.seconds_left', { n: seconds })

function begin(run) {
  Object.assign(run, { drawing: true, turn: run.turn + 1, heard: '', since: 0, line: null, was: addressOf(picturesOf(givesOf(sheets())?.element)[0]) || run.was })
  run.steps.clear()
  for (const { node } of sheets()) if (isInner(node.graph) && papers.has(node)) vanish(papers.get(node))
  lineArt().then(line => { run.line = line })
  hold()
}

/** ComfyUI takes the picture before away as soon as it starts. A copy of it lies there until the first small one comes. */
function hold() {
  const place = !isInner(app.canvas.graph) && worn() && givesOf(sheets()), image = place && picturesOf(place.element)[0]
  if (!image?.complete || !image.naturalWidth) return
  const its = paperOn(place), side = its.sides[its.top ^= 1]
  if (!lay(its, image.naturalWidth / image.naturalHeight)) return
  appear(its)
  Object.assign(side, { width: image.naturalWidth, height: image.naturalHeight })
  side.getContext('2d').drawImage(image, 0, 0)
  its.box.dataset.painted = ''
  side.style.zIndex = 2
  its.sides[its.top ^ 1].style.zIndex = 1
  its.run.style.setProperty('--ul-at', 0)
}

async function take(graph, run, { preview, at, share }) {
  run.heard = preview
  const { turn } = run
  try {
    const picture = await (await fetch(preview)).blob(), image = await createImageBitmap(picture)
    if (run.turn !== turn) return
    if (!run.steps.has(at)) run.steps.set(at, [])
    keep(run.steps.get(at), { share, picture }, KEPT)
    const place = run.drawing && run.heard === preview && graph === front() && worn() && placeFor(at)
    if (!place) return
    const its = paperOn(place)
    lay(its, image.width / image.height)
    appear(its)
    hand(its, { image, share })
    draw(its, share, isInner(place.node.graph) ? null : run.line)
  } catch {
    run.heard = ''
  }
}

/** The finished picture is ComfyUI's own. Ours stays above it until that one is there. */
async function end(graph, run, phase) {
  run.drawing = false
  const place = !isInner(app.canvas.graph) && givesOf(sheets()), its = place && papers.get(place.node)
  for (const { element, node } of sheets()) {
    element?.removeAttribute('data-ul-developing')
    if (papers.has(node)) delete papers.get(node).box.dataset.runs
  }
  if (phase === 'done' && place) {
    const fresh = () => place.element.querySelector('video') || picturesOf(place.element).some(image => addressOf(image) !== run.was && image.complete && image.naturalWidth)
    for (const until = performance.now() + (its?.box.dataset.shown === undefined ? 400 : ARRIVES); !fresh() && performance.now() < until && !run.drawing;) await new Promise(done => setTimeout(done, 40))
    const now = addressOf(picturesOf(place.element)[0])
    if (run.was && now && now !== run.was) run.before = run.was
  }
  if (run.drawing) return
  if (its) vanish(its)
  // The sheets may have been laid anew while the finished picture was on its way.
  if (isInner(app.canvas.graph) || graph !== front()) return
  const now = papers.get(givesOf(sheets())?.node)
  if (now && now !== its) vanish(now)
}

function look(now = moment()) {
  const graph = front(), run = markOf(graph) && runOf(graph)
  left.textContent = run && now.phase === 'drawing' && now.left !== null ? inWords(now.left) : ''
  if (!run) return
  if (now.phase !== 'drawing') return run.drawing ? void end(graph, run, now.phase) : undefined
  if (!run.drawing) begin(run)
  if (now.preview && now.preview !== run.heard) take(graph, run, now)
  if (!worn()) return
  const place = placeFor(now.at), all = sheets()
  for (const { element } of all) element?.toggleAttribute('data-ul-developing', element === place?.element)
  if (!place || !(now.share > 0 || now.preview)) return
  if (isInner(place.node.graph) && !run.steps.has(now.at)) return
  run.since ||= performance.now()
  // The picture before stays until the first small one is there, or until it is clear that none will come.
  if (!run.steps.size && picturesOf(place.element).length && performance.now() - run.since < BLIND) return
  const its = paperOn(place)
  appear(its)
  draw(its, now.share, isInner(place.node.graph) ? null : run.line)
  onlyOurs(all)
}
follow(look)

/** ComfyUI would show the small picture on the sheet that draws as well, and push its settings away. */
function onlyOurs(all) {
  const outside = !isInner(app.canvas.graph), gives = outside && givesOf(all)
  for (const { node, element } of all) element?.toggleAttribute('data-ul-shown-elsewhere', Boolean(node.subgraph && (gives || papers.get(node)?.box.dataset.shown !== undefined)))
}

/** Back from inside, from another tab or after loading: what is true now lies there at once. */
standing(async (all, why) => {
  const run = why !== 'left' && runs.get(front())
  const gives = why !== 'left' && givesOf(all)
  if (gives && !isInner(gives.node.graph)) own(gives.node, 'left', left, { head: true })
  onlyOurs(all)
  if (!run) return
  for (const [at, list] of run.steps) {
    const place = placeFor(at), step = list.at(-1)
    if (!place || !(run.drawing || isInner(place.node.graph))) continue
    const image = await createImageBitmap(step.picture)
    if (!(run.drawing || isInner(place.node.graph)) || !place.element.isConnected) continue // it was finished or laid anew meanwhile
    const its = paperOn(place)
    if (!lay(its, image.width / image.height)) continue
    appear(its)
    paint(its, { image, share: step.share }, true)
    draw(its, run.drawing && moment().at === at ? moment().share : 0, null)
  }
  look()
})

/** The picture before lies under the new one: press on it and it shows. */
const seenFrom = shown => api.apiURL(`/view?${new URLSearchParams(shown)}`)
async function findBefore(graph) {
  const run = runOf(graph), { sheet, version } = markOf(graph)
  if (run.before !== undefined || !sheet) return
  run.before = ''
  const { versions = [] } = await ask('read_sheet', { sheet }).catch(() => ({}))
  const older = versions.slice(0, versions.findIndex(each => each.id === version)).filter(each => each.picture).at(-1)
  if (!older || run.before) return
  const [filename, ...folders] = older.picture.split('/').reverse()
  run.before = seenFrom({ filename, subfolder: folders.reverse().join('/'), type: 'output' })
}

const under = event => {
  if (!markOf(front()) || !worn() || isInner(app.canvas.graph) || runOf(front()).drawing) return
  const gives = givesOf(sheets()), image = gives?.element.contains(event.target) && picturesOf(gives.element)[0], box = image && image.getBoundingClientRect()
  if (box && !event.target.closest('button') && event.clientX > box.left && event.clientX < box.right && event.clientY > box.top && event.clientY < box.bottom) return gives
}
let press = null
document.addEventListener('pointerover', event => under(event) && findBefore(front()), { passive: true })
document.addEventListener('pointerdown', event => {
  const place = event.button === 0 && under(event), address = place && runOf(front()).before
  if (!address) return
  press = { its: paperOn(place), x: event.clientX, y: event.clientY, due: setTimeout(() => lift(press.its, address), PRESSED) }
}, { capture: true, passive: true })
function lift(its, address) {
  its.before.src = address
  if (!lay(its)) return
  Object.assign(its.view.style, { left: 0, top: 0, width: '100%', height: '100%' })
  its.box.dataset.before = ''
  left.textContent = say('editor.the_one_before')
}
/** The picture at this address lies on the sheet until it is called without one, or until the finger is up. */
export function holdBefore(address) {
  const place = address && worn() && !isInner(app.canvas.graph) && givesOf(sheets())
  if (!place) return release()
  press = { its: paperOn(place) }
  lift(press.its, address)
}
function release() {
  if (!press) return
  clearTimeout(press.due)
  delete press.its.box.dataset.before
  press = null
  look()
}
document.addEventListener('pointermove', event => press?.due && Math.hypot(event.clientX - press.x, event.clientY - press.y) > 4 && release(), { capture: true, passive: true })
for (const over of ['pointerup', 'pointercancel']) document.addEventListener(over, release, { capture: true, passive: true })
