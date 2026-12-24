import { drawer } from '../stage/draw.js'
import { clamp, radians, round } from '../stage/math.js'
import { Setting } from '../stage/setting.js'
import { between, fetchSolid, inSize, posed } from './glb.js'

/** Where one stands at first when no picture tells it, as `solid/drawing.py` draws the cover. Change both. */
const LENS = 60, TURN = 30, UP = 10, ROOM = 1.08, LAMP = { height: 42, strength: 0.75 }, BESIDE_US = -48, GROUND = [0.78, 0.82, 0.8]
const AROUND = Array.from({ length: 24 }, (_, n) => n * Math.PI / 12)
const ONCE = 6500, BENDS = 380, SHARPEST = 2

/**
 * A solid thing to turn under the hand. Returns `{ element, camera(size), look({ turn, up, near }), lamp(), pose(turns), hand(which), left(), metres() }`; `size` is the shape of the picture that is to show the same.
 *
 * `file` is its GLB, `cover` the picture that stands there until it is open, or for good where a browser has no WebGL 2. `drags` is
 * what the hand moves: `turn` or `lamp`. `about` names it for somebody who does not see it. `shown` is how the picture showed it: `turn`, `up`, `ground`.
 * `failed` is called where it stays the picture. `from` is what `left()` said of the same thing before: it stands as it was left and does not present itself again.
 */
export function turntable({ file, cover, about, shown = {}, from = null, ready = () => {}, failed = () => {}, still = matchMedia('(prefers-reduced-motion: reduce)').matches }) {
  const element = Object.assign(document.createElement('div'), { className: 'turntable', tabIndex: 0 })
  element.setAttribute('role', 'application')
  element.setAttribute('aria-label', about)
  const picture = Object.assign(new Image(), { src: cover, alt: '', draggable: false }), canvas = document.createElement('canvas')
  element.append(picture, canvas)

  const begins = { turn: shown.turn ?? TURN, up: shown.up ?? UP, near: 1 }, lit = { ...LAMP, comes_from: begins.turn + BESIDE_US }
  let at = { ...from?.at ?? begins }, lamp = { ...from?.lamp ?? lit }, drags = from?.drags ?? 'turn', solid = null, whole = null, drawn = null, setting = null, due = 0, last = 0, drift = 0, presenting = 0, wanted = null, stood = null, bending = null
  const skin = { size: [1, 1, 1] }

  element.dataset.hand = drags
  /** As near as it goes without cutting anything off while the thing turns once round. */
  function away(up) {
    const reach = Math.hypot(skin.size[0], skin.size[2]) / 2, half = skin.size[1] / 2
    return Math.max(...AROUND.flatMap(angle => [-half, half].map(level => {
      const across = reach * Math.cos(angle), deep = reach * Math.sin(angle)
      return level * Math.sin(up) + deep * Math.cos(up) + Math.max(Math.abs(across), Math.abs(level * Math.cos(up) - deep * Math.sin(up))) * LENS / 18
    }))) * ROOM
  }
  const middle = () => [0, skin.size[1] / 2, 0]

  /** The thing turns and the lamp stays in the room, so for the stage both go around it together. */
  function camera([width, height] = [1, 1]) {
    const up = radians(at.up), far = away(up) / at.near, turn = radians(at.turn), [, y] = middle()
    return { at: [round(Math.sin(turn) * Math.cos(up) * far, 4), round(Math.cos(turn) * Math.cos(up) * far, 4)], height: round(Math.max(y + Math.sin(up) * far, 0.02), 4), lens: round(LENS * Math.min(width, height) / Math.max(width, height), 2), looks_at: [0, round(y, 4), 0] }
  }
  const shining = () => ({ ...lamp, comes_from: round(((lamp.comes_from + at.turn - begins.turn + 180) % 360 + 360) % 360 - 180, 1) })

  function draw(now) {
    due = 0
    const passed = Math.min(now - (last || now), 60)
    last = now
    if (presenting) {
      const share = Math.min((presenting += passed) / ONCE, 1)
      at.turn = begins.turn + 360 * (share < 1 ? share * share * (3 - 2 * share) : 1)
      if (share === 1) { presenting = 0; at.turn = begins.turn }
    } else if (Math.abs(drift) > 0.002) {
      at.turn += drift * passed
      drift *= Math.exp(-passed / 260)
    }
    if (bending) {
      const share = Math.min((bending.passed += passed) / BENDS, 1)
      stood = share < 1 ? between(bending.from, wanted, share * share * (3 - 2 * share)) : wanted
      if (share === 1) bending = null
      wear(share < 1 ? posed(solid, stood) : whole)
    }
    const width = Math.round(element.clientWidth * Math.min(devicePixelRatio, SHARPEST)), height = Math.round(element.clientHeight * Math.min(devicePixelRatio, SHARPEST))
    if (!width || !drawn) return
    if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height })
    const stage = { size: [width, height], camera: camera([width, height]), lamp: shining(), things: [{ name: 'it', shape: 'solid', of: file, at: [0, 0], turn: 0, size: skin.size }] }
    drawn.draw(stage, setting.placed(stage), '', { painted: true, ground: shown.ground ?? GROUND })
    element.classList.add('open')
    if (presenting || bending || Math.abs(drift) > 0.002) later()
    else last = 0
  }
  const later = () => { due ||= requestAnimationFrame(draw) }

  /** On the stage nothing is smaller than a metre, or light and shadow would not fit it. */
  function wear(next) {
    const size = [0, 1, 2].map(axis => Math.max(next.high[axis] - next.low[axis], 1e-6)), times = Math.max(1, 1 / Math.max(...size))
    skin.size = size.map(side => side * times)
    const skinned = inSize(next, skin.size)
    setting.shape = () => skinned
    later()
  }

  function begin() {
    const surface = canvas.cloneNode()
    if (!surface.getContext('webgl2')) return failed()
    setting = new Setting({ body: {}, poses: {} })
    drawn = drawer(canvas, setting)
    stood = solid.bones ? wanted : null
    whole = stood ? posed(solid, stood) : solid
    wear(whole)
    if (!still && !from) presenting = 1
    ready()
  }

  function pose(turns) {
    wanted = turns
    if (!drawn || !solid.bones) return
    whole = turns ? posed(solid, turns) : solid
    bending = { from: stood, passed: still ? BENDS : 0 }
    later()
  }

  const halt = () => { presenting = drift = 0; element.classList.add('touched') }

  function push(right, down) {
    if (drags === 'lamp') lamp = { ...lamp, comes_from: lamp.comes_from + right * 0.5, height: clamp(lamp.height - down * 0.35, 4, 86) }
    else { at.turn -= right * 0.45; at.up = clamp(at.up + down * 0.35, -4, 82) }
    later()
  }

  const fingers = new Map()
  element.onpointerdown = event => {
    if (event.button) return
    element.setPointerCapture(event.pointerId)
    fingers.set(event.pointerId, [event.clientX, event.clientY, event.timeStamp])
    halt()
    element.classList.add('held')
  }
  element.onpointermove = event => {
    const before = fingers.get(event.pointerId)
    if (!before) return
    const apart = () => { const [one, two] = [...fingers.values()]; return two ? Math.hypot(one[0] - two[0], one[1] - two[1]) : 0 }, was = apart()
    const right = event.clientX - before[0], down = event.clientY - before[1], passed = Math.max(event.timeStamp - before[2], 1)
    fingers.set(event.pointerId, [event.clientX, event.clientY, event.timeStamp])
    if (was) { at.near = clamp(at.near * apart() / was, 0.6, 6); return later() }
    push(right, down)
    drift = drags === 'turn' && !still ? -right * 0.45 / passed : 0
    last = 0
  }
  element.onpointerup = element.onpointercancel = event => {
    const before = fingers.get(event.pointerId)
    fingers.delete(event.pointerId)
    if (before && event.timeStamp - before[2] > 60) drift = 0
    if (!fingers.size) element.classList.remove('held')
    later()
  }
  element.addEventListener('wheel', event => { event.preventDefault(); halt(); at.near = clamp(at.near * Math.exp(-event.deltaY * 0.0012), 0.6, 6); later() }, { passive: false })
  element.ondblclick = () => { halt(); at = { ...begins }; lamp = { ...lit }; later() }
  element.onkeydown = event => {
    const step = { ArrowLeft: [-20, 0], ArrowRight: [20, 0], ArrowUp: [0, -14], ArrowDown: [0, 14] }[event.key], near = { '+': 1.15, '=': 1.15, '-': 1 / 1.15 }[event.key]
    if (!step && !near) return
    event.preventDefault()
    halt()
    if (step) push(...step)
    else { at.near = clamp(at.near * near, 0.6, 6); later() }
  }

  const seen = new ResizeObserver(() => { if (drawn) later() })
  seen.observe(element)
  let joined = false
  const gone = new MutationObserver(() => {
    if (element.isConnected) { joined = true; return }
    if (joined) { gone.disconnect(); seen.disconnect(); cancelAnimationFrame(due); drawn?.away(); drawn = null }
  })
  gone.observe(document.body, { childList: true, subtree: true })
  fetchSolid(file).then(found => { solid = found; begin() }).catch(() => failed())

  const look = to => { halt(); at = { ...at, ...to }; later() }

  return { element, camera, look, lamp: shining, pose, hand: which => { drags = which; element.dataset.hand = which }, left: () => ({ at: presenting ? { ...begins } : { ...at }, lamp: { ...lamp }, drags }), metres: () => whole && [0, 1, 2].map(axis => whole.high[axis] - whole.low[axis]) }
}
