import { about, add, back, clamp, column, columns, cross, degrees, dot, join, less, long, round, times, turn, unit } from './math.js'

/** The same figure as `stage/figure.py`, ring for ring. Change both. */
const BEFORE = { hips: 'body', waist: 'hips', chest: 'waist', neck: 'chest', head: 'neck', arm: 'chest', elbow: 'arm', hand: 'elbow', leg: 'body', knee: 'leg', foot: 'knee' }
const LIMBS = new Set(['arm', 'elbow', 'hand', 'leg', 'knee', 'foot'])
export const JOINTS = ['body', 'hips', 'waist', 'chest', 'neck', 'head', ...['left', 'right'].flatMap(side => [...LIMBS].map(limb => `${side}_${limb}`))]
export const sizeOf = joint => ['elbow', 'knee', 'hand', 'foot'].includes(joint.split('_').at(-1)) ? 2 : 3
const HANGING = ['arm', 'thumb', 'leg', 'sole']
const TUBES = [['torso', ''], ['head', ''], ['nose', ''], ...['left', 'right'].flatMap(side => HANGING.map(name => [name, side]))]

const of = (side, limb) => LIMBS.has(limb) ? `${side}_${limb}` : limb
const split = joint => { const at = joint.lastIndexOf('_'); return at < 0 ? ['', joint] : [joint.slice(0, at), joint.slice(at + 1)] }
const depth = joint => { let limb = split(joint)[1], steps = 0; while (limb in BEFORE) { limb = BEFORE[limb]; steps++ } return steps }

export function turned(joint, given = []) {
  const [side, limb] = split(joint), out = side === 'right' ? -1 : 1
  const [a = 0, b = 0, c = 0] = given
  if (limb === 'arm' || limb === 'leg') return join(about(0, -a), about(2, out * b), about(1, out * c))
  if (limb === 'elbow') return join(about(0, -a), about(1, out * b))
  if (limb === 'knee') return join(about(0, a), about(1, out * b))
  if (limb === 'hand') return join(about(2, -out * a), about(0, -b))
  if (limb === 'foot') return join(about(1, out * b), about(0, a))
  return join(about(1, c), about(0, a), about(2, -b))
}

function buildOf(body, build, height) {
  const small = clamp((1.62 - height) / 0.6, 0, 1), legs = 1 - 0.09 * small
  const places = Object.fromEntries(Object.entries(body.builds[build].joints).map(([name, [x, y, z]]) => [name, [x, ['foot', 'knee', 'leg', 'hips'].includes(name) ? y * legs : y - 53 * (1 - legs), z]]))
  return [places, 1 + 0.38 * small]
}

export class Figure {
  constructor(body, build, height, turns) {
    Object.assign(this, { body, build, turns })
    ;[this.rest, this.big] = buildOf(body, build, height)
    this.scale = height / (this.rest.head[1] + 12 * this.big)
    this.frames = { body: turned('body', turns.body) }
    this.places = { body: [0, 0, 0] }
    for (const name of JOINTS.slice(1)) {
      const [side, limb] = split(name), before = of(side, BEFORE[limb]), on = limb === 'leg' ? 'hips' : before
      this.frames[name] = join(this.frames[before], turned(name, turns[name]))
      this.places[name] = name === 'hips' ? [0, 0, 0] : add(this.places[on], turn(this.frames[on], less(this.#rest(side, limb), this.#rest(side, split(on)[1]))))
      if (limb === 'arm') this.places[name] = add(this.places[name], turn(this.frames.chest, this.#shrug(side, join(back(this.frames.chest), this.frames[name]))))
    }
    this.#skin()
  }

  #rest(side, limb) {
    const [x, y, z] = this.rest[limb]
    return times([side === 'right' ? -x : x, y, z], this.scale)
  }

  #shrug(side, arm) {
    const raised = Math.max(0, 0.25 - arm[4] * 0.5) / 0.75
    return times([(side === 'right' ? -1 : 1) * -2.2, 4.4, 0], raised * this.scale)
  }

  #skin() {
    const parts = this.body.builds[this.build], sides = this.body.sides
    const total = TUBES.reduce((sum, [name]) => sum + parts[name].length * sides + 2, 0)
    this.points = new Float32Array(total * 3)
    this.seat = []
    let at = 0
    for (const [name, side] of TUBES) {
      parts[name].forEach(([bone, y], n) => { if (bone === 'hips' || bone === 'leg' && y > -5) for (let k = 0; k < sides; k++) this.seat.push(at + n * sides + k) })
      at += this.#tube(parts[name], side, name === 'sole', at)
    }
    this.faces = facesOf(this.body, this.build)
  }

  #tube(rings, side, sole, start) {
    const sides = this.body.sides, out = side === 'right' ? -1 : 1
    let at = start * 3
    rings.forEach(([bone, first, x, second, wide, ahead, behind], n) => {
      const joint = of(side, bone), scale = this.scale * (bone === 'head' || bone === 'neck' ? this.big : 1)
      const local = sole ? [out * x, second, first] : [out * x, first, second]
      const middle = add(this.places[joint], times(turn(this.frames[joint], local), scale))
      let frame = this.frames[joint]
      const near = [n - 1, n + 1].filter(other => rings[other] && rings[other][0] !== bone).map(other => of(side, rings[other][0]))[0]
      if (near && !sole) {
        const bent = this.places[depth(near) > depth(joint) ? near : joint]
        frame = between(frame, this.frames[near], long(less(middle, bent)) / (this.scale * 100))
      }
      const across = column(frame, 0), along = column(frame, sole ? 1 : 2)
      for (let k = 0; k < sides; k++) {
        const angle = k * 2 * Math.PI / sides, s = Math.sin(angle), a = Math.cos(angle) * wide * scale, b = s * (s > 0 ? ahead : behind) * scale
        for (let axis = 0; axis < 3; axis++) this.points[at++] = middle[axis] + across[axis] * a + along[axis] * b
      }
    })
    for (const ring of [0, rings.length - 1]) {
      const sum = [0, 0, 0]
      for (let k = 0; k < sides; k++) for (let axis = 0; axis < 3; axis++) sum[axis] += this.points[(start + ring * sides + k) * 3 + axis] / sides
      for (let axis = 0; axis < 3; axis++) this.points[at++] = sum[axis]
    }
    return at / 3 - start
  }
}

function between(frame, other, away) {
  const share = 0.5 * Math.max(0, 1 - away / 0.09)
  const mixed = frame.map((value, n) => value * (1 - share) + other[n] * share)
  const up = unit(column(mixed, 1)), side = column(mixed, 0)
  const across = unit(less(side, times(up, dot(side, up))))
  return columns(across, up, cross(across, up))
}

const joined = {}
function facesOf(body, build) {
  if (joined[build]) return joined[build]
  const faces = [], sides = body.sides, parts = body.builds[build]
  let start = 0
  for (const [name] of TUBES) {
    const rings = parts[name].length, down = HANGING.includes(name)
    const put = (a, b, c) => down ? faces.push(start + c, start + b, start + a) : faces.push(start + a, start + b, start + c)
    for (let ring = 0; ring < rings - 1; ring++) {
      for (let k = 0; k < sides; k++) {
        const here = ring * sides + k, beside = ring * sides + (k + 1) % sides
        put(here, here + sides, beside)
        put(beside, here + sides, beside + sides)
      }
    }
    for (let k = 0; k < sides; k++) {
      const after = (k + 1) % sides, end = (rings - 1) * sides
      put(rings * sides, k, after)
      put(rings * sides + 1, end + after, end + k)
    }
    start += rings * sides + 2
  }
  return joined[build] = new Uint16Array(faces)
}

/** The turns that bring a hand or a foot to a place beside the figure's middle, with the elbow or knee `towards` a side of its own if one is given. */
export function reach(figure, limb, to, towards) {
  const [side, end] = split(limb), hand = end === 'hand'
  const [first, middle] = hand ? ['arm', 'elbow'] : ['leg', 'knee']
  const root = figure.places[`${side}_${first}`], joint = figure.places[`${side}_${middle}`], before = figure.frames[hand ? 'chest' : 'body']
  const upper = long(less(joint, root)), lower = long(less(figure.places[limb], joint))
  let way = less(to, root)
  const far = clamp(long(way), Math.max(Math.abs(upper - lower) + 0.02, 0.05), (upper + lower) * 0.998)
  way = unit(way)
  const beside = v => less(v, times(way, dot(v, way)))
  let hint = beside(towards ?? less(joint, root))
  if (long(hint) < 0.01) hint = beside(turn(before, hand ? [side === 'right' ? -0.5 : 0.5, -0.6, -0.6] : [0, 0, 1]))
  const along = (upper ** 2 + far ** 2 - lower ** 2) / (2 * far)
  const bent = add(times(way, along), times(unit(hint), Math.sqrt(Math.max(upper ** 2 - along ** 2, 0))))
  const up = times(unit(bent), -1), rest = less(times(way, far), bent), flat = v => less(v, times(up, dot(v, up)))
  let front = times(flat(rest), hand ? 1 : -1)
  // stretched out, the bend says nothing about which way the limb is turned
  if (long(front) < 0.02 * (long(rest) || 1)) front = Math.abs(dot(column(before, 2), up)) < 0.95 ? flat(column(before, 2)) : flat(column(before, 1))
  front = unit(front)
  const bend = degrees(Math.acos(clamp(-dot(unit(rest), up), -1, 1)))
  const kept = turnOf(join(back(figure.frames[`${side}_${first}`]), figure.frames[`${side}_${middle}`]), middle, side)
  return { [`${side}_${first}`]: turnOf(join(back(before), columns(cross(up, front), up, front)), first, side), [`${side}_${middle}`]: [round(bend, 1), kept[1]] }
}

/** The words for a turn: the way back from `turned`. */
export function turnOf(m, limb, side) {
  const out = side === 'right' ? -1 : 1
  let found
  if (limb === 'arm' || limb === 'leg') {
    const aside = Math.asin(clamp(-m[1], -1, 1)), forward = Math.atan2(-m[7], m[4])
    const rest = join(back(join(about(0, -degrees(forward)), about(2, degrees(aside)))), m)
    found = [forward, out * aside, out * Math.atan2(rest[2], rest[0])]
  } else if (limb === 'elbow' || limb === 'knee') found = [Math.atan2(limb === 'elbow' ? -m[7] : m[7], m[4]), out * Math.atan2(m[2], m[0])]
  else found = [Math.asin(clamp(-m[5], -1, 1)), -Math.atan2(m[3], m[4]), Math.atan2(m[2], m[8])]
  return found.map(value => round(degrees(value), 1))
}
