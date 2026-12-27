import { app } from '/scripts/app.js'
import { hang } from '/underlight/page/knobs/hang.js'
import { ask, hear, language, say } from './hub.js'
import { allTold, values } from './live.js'
import { follow } from './moment.js'
import { roomFor } from './place.js'
import { atOnce, door, knobAt, pictureAt, tell, topOf, under } from './rulers.js'
import { h } from './signs.js'
import { current } from './sheet.js'
import { isInner, standing } from './table.js'

const DRAWS = ['waiting', 'drawing'], MOST = 5, TRIES = 60, SIDES = ['width', 'height']
const layer = h('div', { className: 'ul-tried', tabIndex: -1 })
layer.dataset.letters = ''
let hung = null, lies = '', going = {}

/** The pictures of a version that show several values of one setting. A wall of drafts has none: each of those has words of its own. */
const tried = version => {
  const pictures = (version?.pieces ?? []).filter(({ kind }) => kind === 'picture')
  return pictures.length > 1 && pictures.length <= MOST && pictures.every(({ facts }) => !('prompt' in facts) && Object.values(facts).some(fact => typeof fact !== 'object')) ? pictures : []
}
const isStrip = version => tried(version).length > 0 && (DRAWS.includes(version.state) || tried(version).some(({ file }) => file))

/** Where to look first: the first face. Finding it takes a moment on the processor, so it is asked once for a picture. */
const faces = new Map()
function lookAt(version) {
  const its = under(version), name = its && `${current().sheet} ${its.id}`
  if (!its) return null
  if (!faces.has(name)) {
    faces.set(name, null)
    ask('find_parts', { sheet: current().sheet, version: its.id }).then(({ places }) => {
      const found = places.find(({ part }) => part === 'face') ?? places[0]
      if (!found) return
      const [left, top, right, bottom] = found.box
      faces.set(name, { x: (left + right) / 2, y: (top + bottom) / 2 })
      tell()
    }).catch(() => {})
  }
  return faces.get(name)
}

function five({ id }) {
  const version = topOf(), pieces = version?.id === id ? tried(version) : []
  if (!pieces.length) return null
  const { style, ...facts } = pieces[0].facts, names = Object.keys(facts), isSize = SIDES.every(side => side in facts), setting = style ? 'strength' : isSize ? 'size' : names[0]
  const known = knobAt(setting, style), knob = known && !['size', 'seed'].includes(known.kind) ? known : { id: setting, kind: 'choice', name: known?.name ?? say(`cards.dial.${setting}`), title: '' }
  const drawing = DRAWS.includes(version.state), its = drawing && going.version === id ? going : {}, first = pieces.findIndex(({ file }) => !file) + 1
  const pictures = pieces.map(({ file, facts }, index) => {
    const number = index + 1, isNow = drawing && !file && number === (its.place ?? first)
    return {
      number, value: style ? facts.strength : isSize ? SIDES.map(side => facts[side]).join(' × ') : facts[setting], src: file && pictureAt(id, file, { width: 960, number }),
      drawing: isNow, share: isNow ? its.share ?? 0 : 0, preview: isNow && its.preview ? `/underlight/preview/${current().sheet}?number=${its.preview}` : ''
    }
  })
  if (knob.kind === 'number') pictures.sort((one, other) => one.value - other.value)
  const value = style ? version.settings.styles?.find(({ name }) => name === style)?.strength : isSize ? '' : version.settings[setting], [width, height] = SIDES.map(side => pieces[0].facts[side] ?? version.settings[side] ?? version[side])
  return { knob, value, drawing, pictures, ratio: width / height || 1, look: lookAt(version) }
}

/** The picture from before is on top again; the five stay in the way. */
async function closeFive({ id }) {
  const version = topOf(), its = version?.id === id && under(version), { sheet } = current()
  if (version && DRAWS.includes(version.state)) await ask('stop', { id: sheet })
  if (its) await ask('put_on_top', { sheet, version: its.id })
}

const own = {
  ...door, five, closeFive,
  stop: () => ask('stop', { id: current().sheet }),
  pickOne: (number, { id }) => ask('pick_one', { sheet: current().sheet, version: id, number }),
  async drawWith(version, knob, value) {
    const { id } = under(topOf()) ?? {}
    await closeFive(version)
    for (let left = TRIES; left && current()?.version !== id; left--) await new Promise(done => setTimeout(done, 50))
    door.turn(knob.style ? { styles: values().styles.value.map(style => style.name === knob.style ? { ...style, strength: value } : style) } : { [knob.id]: value }, { still: false })
    door.letGo()
    await allTold()
    // where letting go draws, it has begun already
    if (!atOnce()) await app.queuePrompt(0)
  }
}

/** The five lie over the table, not on a sheet: what is there for a minute has no place in somebody's file. */
function show() {
  const version = topOf(), is = Boolean('underlight' in document.documentElement.dataset && current()?.version && !isInner(app.canvas.graph) && isStrip(version))
  if (!is) return leave()
  const { left, top, right, bottom } = roomFor()
  layer.style.cssText = `left:${left}px;top:${top}px;width:${right - left}px;height:${bottom - top}px`
  const key = `${current().sheet} ${version.id} ${language()}`
  if (key !== lies) {
    lies = key
    hung = hang(own, version)
    layer.replaceChildren(hung)
  }
  if (layer.isConnected) return
  document.body.append(layer)
  document.documentElement.toggleAttribute('data-ul-tried', true)
  if (!document.activeElement?.matches('input, textarea')) layer.focus({ preventScroll: true })
}
function leave() {
  if (!lies) return
  lies = ''
  hung = null
  layer.replaceChildren()
  layer.remove()
  document.documentElement.removeAttribute('data-ul-tried')
}
for (const event of ['keydown', 'pointerdown', 'wheel', 'copy', 'paste', 'contextmenu']) layer.addEventListener(event, told => {
  if (told.key === 'Escape' && !told.target.matches('input')) closeFive(topOf())
  told.stopPropagation()
})

hear(told => {
  if (told.sheet !== current()?.sheet || !['progress', 'preview'].includes(told.kind)) return
  if (going.version !== told.version || (told.place && told.place !== going.place)) going = { version: told.version, place: told.place }
  if (told.kind === 'preview') going.preview = told.number
  else if (told.place) going.share = told.of_place
  if (lies) tell()
})
door.heed(show)
follow(show)
standing((all, why) => why === 'left' ? leave() : show())
addEventListener('resize', () => requestAnimationFrame(show))
