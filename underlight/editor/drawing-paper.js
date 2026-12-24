import { say } from './hub.js'
import { follow, MOVES, moment } from './moment.js'
import { own } from './own.js'
import { ruled } from './pencil.js'
import { finished, givenTo, lyingAt } from './inside.js'
import { steps } from './developing.js'
import { layAgain } from './place.js'
import { inOrder } from './plan.js'
import { front, isInner, named, paints, sheetAt, sheets, standing } from './table.js'

const SHAPES = { wide: [1216, 832], square: [1024, 1024], tall: [832, 1216] }
const EDGE = 24, OVER = 9, SAME = .02
const COMES = [['editor.blank.moves', /^Save(Video|Animated|WEBM)|^UnderlightSaveClip$/], ['editor.blank.solid', /^UnderlightKeepSolid$|^SaveGLB$/]]
/** What will come onto this sheet. A folded part is known by what lies in it. */
export const coming = node => COMES.find(([, kind]) => [node, ...node.subgraph?.nodes ?? []].some(({ type }) => kind.test(type)))?.[0] ?? 'editor.blank'
const outside = () => front().nodes.map(node => ({ node }))
const papers = new WeakMap()

/** How wide and high the next picture will be, as far as the sheets tell. */
function shape(all) {
  const field = name => all.flatMap(({ node }) => node.widgets ?? []).find(each => each.name === name)?.value
  const wide = field('width'), high = field('height')
  if (wide > 0 && high > 0) return [wide, high]
  if (SHAPES[field('shape')]) return SHAPES[field('shape')]
  const given = all.find(({ role, element }) => role === 'given' && element?.querySelector('.image-preview img')?.naturalWidth)?.element.querySelector('.image-preview img')
  return given ? [given.naturalWidth, given.naturalHeight] : null
}

/** How far down ComfyUI's own controls reach on this sheet. The ruled frame begins below them. */
function taken(element) {
  const box = element.getBoundingClientRect(), by = element.clientHeight / box.height
  const rows = [...(element.closest('.lg-node')?.querySelectorAll('[data-testid=node-widget]') ?? [])].filter(row => row.offsetHeight)
  return Math.round(Math.max(0, ...rows.map(row => (row.getBoundingClientRect().bottom - box.top) * by)))
}

function rule(paper) {
  const width = paper.element.clientWidth
  if (!width) return
  const top = taken(paper.element), height = paper.element.clientHeight - top
  if (!paper.picture.hidden) return lieWhole(paper, width, top, height)
  if (height < 4 * EDGE) return paper.element.style.setProperty('visibility', 'hidden')
  paper.element.style.visibility = ''
  paper.element.style.paddingTop = `${top}px`
  const room = [width - 2 * EDGE, height - 2 * EDGE], [wide, high] = paper.shape ?? room, by = Math.min(room[0] / wide, room[1] / high)
  const w = Math.round(wide * by), h = Math.round(high * by), x = (width - w) / 2, y = top + (height - h) / 2, key = [x, y, w, h].join()
  if (paper.key === key) return
  paper.key = key
  paper.words.style.maxWidth = `${w - 2 * EDGE}px`
  const line = (seed, ax, ay, bx, by) => ruled([x + ax, y + ay], [x + bx, y + by], { seed })
  paper.path.setAttribute('d', [
    line(41, -OVER, 0, w + OVER - 2, 0), line(43, -OVER + 3, h, w + OVER, h), line(47, 0, -OVER + 2, 0, h + OVER), line(53, w, -OVER, w, h + OVER - 3),
    line(5, w / 2, -10, w / 2, 14), line(6, w / 2, h - 14, w / 2, h + 10), line(7, -10, h / 2, 14, h / 2), line(8, w - 14, h / 2, w + 10, h / 2),
  ].join(''))
}

/** Inside, a sheet shows the picture it was given or gave: from edge to edge, below what is written on it. */
function lieWhole({ element, picture }, width, top, height) {
  const gap = top ? EDGE / 2 : 0, [wide, high] = [picture.naturalWidth ?? picture.videoWidth, picture.naturalHeight ?? picture.videoHeight], by = Math.min(width / wide, Math.max(height - gap, 0) / high) || 0, w = wide * by, h = high * by
  element.style.visibility = h < 60 ? 'hidden' : ''
  Object.assign(picture.style, { left: `${(width - w) / 2}px`, top: `${top + gap}px`, width: `${w}px`, height: `${h}px` })
}

const pictureOn = element => element?.querySelector('.image-preview [role=region] img')
/** The other given picture of the same shape lies behind each one, to be seen where that has a hole. */
function lieBehind(given) {
  const pictures = given.map(({ element }) => pictureOn(element)).filter(picture => picture?.naturalWidth)
  for (const { element } of given) {
    const own = pictureOn(element), other = pictures.find(each => each !== own && each.naturalWidth === own?.naturalWidth && each.naturalHeight === own?.naturalHeight)
    if (other) element.style.setProperty('--ul-behind', `url("${other.src}")`)
    else element.style.removeProperty('--ul-behind')
  }
}

const grown = new ResizeObserver(all => all.forEach(({ target }) => rule(papers.get(target))))

/** What lies on the paper: a picture, or a clip that plays over and over without a sound. */
function faceOf(paper, moves) {
  const face = moves ? Object.assign(document.createElement('video'), { muted: true, loop: true, playsInline: true, autoplay: !matchMedia('(prefers-reduced-motion: reduce)').matches }) : Object.assign(new Image(), { alt: '', draggable: false })
  face.hidden = true
  face.addEventListener(moves ? 'loadedmetadata' : 'load', () => (rule(paper), layAgain()))
  return face
}

function lies(paper, address) {
  const moves = MOVES.test(new URL(address, location).searchParams.get('filename') ?? '')
  if (moves !== (paper.picture.localName === 'video')) {
    const face = faceOf(paper, moves)
    paper.picture.replaceWith(face)
    paper.picture = face
  }
  paper.picture.hidden = false
  if (paper.picture.getAttribute('src') !== address) paper.picture.src = address
}

function paperFor(node) {
  if (papers.has(node)) return papers.get(node)
  const element = Object.assign(document.createElement('div'), { className: 'ul-blank' }), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg')
  element.dataset.underlightPicture = ''
  const path = svg.appendChild(document.createElementNS('http://www.w3.org/2000/svg', 'path')), words = document.createElement('p')
  const paper = { element, path, words, picture: null, shape: null, key: '' }
  paper.picture = faceOf(paper, false)
  element.append(svg, words, paper.picture)
  papers.set(node, paper).set(element, paper)
  grown.observe(element)
  return paper
}

/** Whether something is to be seen where the paper would lie: a picture that has arrived, a clip, or ComfyUI's word that it cannot find the picture. */
function shows(element) {
  const place = element.querySelector('[data-media-region]'), picture = place?.querySelector('img')
  if (!picture) return Boolean(place?.querySelector('video, audio, canvas, [class*=image-off]'))
  if (picture.complete) return true
  for (const event of ['load', 'error']) picture.addEventListener(event, soon, { once: true })
  return false
}

/** A picture runs to the edge of its sheet when it has the shape of it. Another one is shown whole, on the paper. */
function fit(element) {
  const picture = pictureOn(element)
  if (!picture) return
  const measure = () => {
    const box = picture.parentElement
    element.toggleAttribute('data-ul-fits', Math.abs(picture.naturalWidth / picture.naturalHeight * box.clientHeight / box.clientWidth - 1) <= SAME)
  }
  picture.complete && picture.naturalWidth ? measure() : picture.addEventListener('load', () => (measure(), soon()), { once: true })
}

/** Whether a picture grows here, may still come, or grew here a moment ago. Beside a finished picture empty paper would look like one that is missing. */
const waits = node => paints(node) && (moment().phase !== 'done' || [...steps().keys()].some(at => sheetAt(at)?.node === node))

/** What goes into the parts inside, each picture on the first part it comes to. On a later one it would look like what that part made, and a field of words takes all the room there is. */
function goingIn(all) {
  const byId = new Map(all.map(({ node }) => [String(node.id), node])), written = new Set(all.filter(({ element }) => element?.querySelector('[data-part=widget-textarea]')).map(({ node }) => node)), links = [...all[0]?.node.graph.links.values() ?? []], first = new Map()
  for (const id of inOrder([...byId.keys()], links.map(link => [String(link.origin_id), String(link.target_id)]))) {
    const node = byId.get(id), address = node.subgraph && !written.has(node) ? givenTo(node) : ''
    if (address && ![...first.values()].includes(address)) first.set(node, address)
  }
  return first
}

function lay() {
  const all = sheets(), inner = isInner(all[0]?.node.graph), wanted = shape(inner ? outside() : all), into = inner ? goingIn(all) : new Map()
  lieBehind(all.filter(({ element, role }) => element && role === 'given'))
  for (const { node, element, role } of all) {
    if (!element) continue
    if (role === 'gives' || role === 'given') fit(element)
    const address = !inner ? lyingAt(named(node)) : role === 'gives' ? finished() : into.get(node) ?? ''
    if (role !== 'gives' && !address && !waits(node)) {
      if (paints(node) && papers.get(node)?.element.isConnected) papers.get(node).element.remove(), element.removeAttribute('data-ul-blank'), layAgain()
      continue
    }
    if (address) {
      const paper = paperFor(node)
      element.removeAttribute('data-ul-blank')
      paper.element.classList.add('ul-inlaid')
      lies(paper, address)
      own(node, 'blank', paper.element, { over: true })
      rule(paper)
      continue
    }
    const blank = paints(node) || !shows(element)
    element.toggleAttribute('data-ul-blank', blank)
    if (!blank) {
      if (papers.has(node)) papers.get(node).element.remove()
      continue
    }
    const paper = paperFor(node), comes = isInner(node.graph) && !paper.element.isConnected
    paper.shape = wanted
    paper.picture.hidden = true
    paper.element.classList.remove('ul-inlaid')
    // a picture that is only being fetched says nothing
    const words = role !== 'gives' || moment().phase === 'done' ? '' : say(coming(node))
    if (paper.words.textContent !== words) paper.words.textContent = words
    own(node, 'blank', paper.element, { over: true })
    rule(paper)
    if (comes) layAgain()
  }
}

let due = 0
const soon = () => { if (sheets().length) clearTimeout(due), due = setTimeout(lay, 80) }
const changed = new MutationObserver(soon), pulled = new ResizeObserver(soon)

standing(all => {
  changed.disconnect()
  pulled.disconnect()
  for (const element of document.querySelectorAll('[data-ul-blank], [data-ul-fits]')) for (const mark of ['data-ul-blank', 'data-ul-fits']) element.removeAttribute(mark)
  for (const element of document.querySelectorAll('.lg-node[style*="--ul-behind"]')) element.style.removeProperty('--ul-behind')
  lay()
  for (const { element, role } of all) if (element && (role === 'gives' || role === 'given')) changed.observe(element, { childList: true, subtree: true }), pulled.observe(element)
})
follow(soon)
document.addEventListener('input', soon, true)
document.addEventListener('click', soon, true)
