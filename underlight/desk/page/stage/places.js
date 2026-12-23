import { add, around, clamp, degrees, dot, less, long, round, times, turn, unit } from './math.js'
import { Seeing } from './seeing.js'
import { inside, joint, looksFrom, outside } from './setting.js'
import { stepsOf } from './shapes.js'

/** As high as somebody steps up in passing. Behind anything higher they stand. */
const STEP_UP = 0.7, BODY = 0.16
const STEPPED = ['box', 'cylinder', 'table', 'stairs']

const isPerson = thing => thing.shape === 'figure'
const isWall = thing => thing.shape === 'wall'
const soles = one => Math.min(joint(one, 'left_foot')[1], joint(one, 'right_foot')[1]) - 0.04 * one.thing.height
const topOf = one => one.foot[1] + one.thing.size[1]
const onPlan = (one, place) => { const [x, , z] = inside(one, [place[0], one.foot[1], place[2]]); return [x, z] }
const corners = ({ foot, frame, figure, thing }) => { const [wide, , deep] = figure ? [0.5, 0, 0.5] : thing.size; return [-1, 1].flatMap(x => [-1, 1].map(z => add(foot, turn(frame, [x * wide / 2, 0, z * deep / 2])))) }

/** Where things find their place on a stage as it is seen now. Nothing here changes the stage. */
export class Places {
  /** `standing` is everything on the stage, `visible` what of it is drawn. */
  constructor({ stage, standing, visible = standing, setting, seeing = new Seeing(stage) }) {
    Object.assign(this, { stage, standing, visible, setting, seeing })
    const { right } = seeing.eyes
    this.side = unit([right[0], 0, right[2]])
    this.ahead = [this.side[2], 0, -this.side[0]]
    this.facing = Math.round(looksFrom(stage.camera))
  }

  #restsOn(thing, name, seen = 0) { return Boolean(thing?.on) && seen < 9 && (thing.on === name || this.#restsOn(this.stage.things.find(other => other.name === thing.on), name, seen + 1)) }

  /**
   * Where a thing lands whose foot is at this place of the picture: on the top of what the hand is over, else on the floor. People step
   * onto what is low and onto the step the hand is over, and stand behind what is higher. Nothing else goes behind something larger: it
   * lands on top of that, where one sees it. `past` was in front of it from the beginning.
   */
  landing(thing, spot, past, fresh = false) {
    const { seeing } = this, { eye } = seeing.eyes, person = isPerson(thing), wall = isWall(thing), far = Math.max(long(less(this.stage.camera.looks_at, eye)), 1)
    const others = wall ? [] : this.standing.filter(one => !one.figure && !isWall(one.thing) && one.thing.name !== thing.name && !this.#restsOn(one.thing, thing.name))
    const solid = others.filter(one => one.thing.name !== past), hit = seeing.hit(spot, solid, this.setting), stairs = hit?.one.thing.shape === 'stairs'
    let best = null
    for (const under of others) {
      if (under.thing.shape === 'stairs') continue
      const high = topOf(under), place = seeing.onLevel(spot, high), local = place && inside(under, place)
      if (!local || Math.abs(local[0]) > under.thing.size[0] / 2 || Math.abs(local[2]) > under.thing.size[2] / 2) continue
      if (!best || high > best.high) best = { high, place, under }
    }
    if (best && !(stairs && hit.far < long(less(best.place, eye)))) return { on: best.under, at: best.place }
    if (hit && (person ? stairs || STEPPED.includes(hit.one.thing.shape) && topOf(hit.one) <= STEP_UP : true)) {
      const floor = seeing.onLevel(spot, 0)
      if (!floor || hit.far < long(less(floor, eye)) - 0.05) return this.#onto(hit, thing)
    }
    let place = seeing.onLevel(spot, 0)
    if (place && fresh && long(less(place, eye)) > Math.max(9, far * 2.5)) place = null
    if (!fresh) return place && { on: null, at: this.#beside(thing, place, others) }
    if (!place) { const way = seeing.way(spot), flat = unit([way[0], 0, way[2]]), low = seeing.onLevel([spot[0], 0.86], 0), away = low ? clamp(Math.hypot(low[0] - eye[0], low[2] - eye[2]), far, 9) : far; place = [eye[0] + flat[0] * away, 0, eye[2] + flat[2] * away] }
    if (person || wall) return { on: null, at: this.#beside(thing, place, others) }
    const middle = [place[0], (thing.size?.[1] ?? 1) * 0.6, place[2]], before = seeing.hit(seeing.spot(middle), solid, this.setting)
    return before && before.far < long(less(middle, eye)) - 0.05 ? this.#onto(before, thing) : { on: null, at: place }
  }

  #onto({ one, place }, thing) {
    const local = inside(one, place), { shape, size } = one.thing, edge = n => { const free = Math.max(size[n] - (thing.size?.[n] ?? 0.3), 0) / 2; return clamp(local[n], -free, free) }
    if (shape !== 'stairs') return { on: one, at: outside(one, [edge(0), size[1], edge(2)]) }
    const count = stepsOf(size[1]), step = clamp(Math.floor((size[2] / 2 - local[2]) / size[2] * count + 0.02), 0, count - 1)
    return { on: one, at: outside(one, [edge(0), size[1] * (step + 1) / count, size[2] / 2 - size[2] * (step + 0.5) / count]) }
  }

  /** Whoever stands on the floor stands beside things and not in them. A box one looks out of is a room, and one stands in it. */
  #beside(thing, place, others) {
    if (!isPerson(thing) || this.setting.sits(thing)) return place
    for (const one of others) {
      if (one.thing.shape === 'solid' || one.foot[1] > 0.3) continue
      const half = [one.thing.size[0] / 2 + BODY, one.thing.size[2] / 2 + BODY], [x, z] = onPlan(one, place), eye = onPlan(one, this.seeing.eyes.eye)
      if (Math.abs(x) >= half[0] || Math.abs(z) >= half[1] || Math.abs(eye[0]) < half[0] && Math.abs(eye[1]) < half[1]) continue
      const aside = half[0] - Math.abs(x) < half[1] - Math.abs(z), out = value => value < 0 ? -1 : 1
      place = outside(one, aside ? [out(x) * half[0], -one.foot[1], z] : [x, -one.foot[1], out(z) * half[1]])
    }
    return place
  }

  /** Where a new thing stands on the floor whole in the picture, clear of everything and with nothing before it. The middle comes first, near before far. `beside` is who a new person comes to: next to them as one sees it, neither before nor behind. */
  clearing({ size = [0.5, 1.65, 0.5] }, beside = null) {
    const { stage, seeing, setting } = this, { eye } = seeing.eyes, to = stage.camera.looks_at, [wide, high, deep] = size, radius = Math.hypot(wide, deep) / 2
    const far = Math.max(Math.hypot(to[0] - eye[0], to[2] - eye[2]), 0.8), floor = [eye[0], 0, eye[2]]
    const solid = this.standing.filter(one => !isWall(one.thing)), walls = this.standing.filter(one => isWall(one.thing))
    const reach = one => one.figure ? 0.3 : Math.hypot(one.thing.size[0], one.thing.size[2]) / 2
    const cost = (place, by, across) => { const off = beside && less(place, beside.foot); return off ? Math.abs(dot(off, this.ahead)) * 2 + Math.abs(Math.hypot(off[0], off[2]) - 1) + Math.abs(across) : by + Math.abs(across) * 2.5 }
    const tries = [1, 1.15, 1.3, 1.7, 2.3, 3, 4].filter(by => far * by <= 14).flatMap(by => [0, -0.14, 0.14, -0.26, 0.26, -0.36, 0.36].map(across => {
      const place = add(add(floor, times(this.ahead, far * by)), times(this.side, across * stage.size[0] / seeing.zoom * far * by))
      return { place, cost: cost(place, by, across) }
    })).sort((a, b) => a.cost - b.cost)
    for (const { place } of tries) {
      if (solid.some(one => Math.hypot(one.foot[0] - place[0], one.foot[2] - place[2]) < reach(one) + radius + 0.05)) continue
      const feet = [-1, 1].flatMap(x => [-1, 1].map(z => [place[0] + x * wide / 2, 0, place[2] + z * deep / 2]))
      if (feet.some(([x, , z]) => [0, high].some(y => { const [across, down, off] = seeing.spot([x, y, z]); return off < 0.3 || across < 0.04 || across > 0.96 || down < 0.04 || down > 0.96 }))) continue
      if (walls.some(wall => [place, ...feet].some(foot => shutOff(wall, floor, foot)))) continue
      const hidden = (wide < 0.8 ? [-0.4, 0, 0.4] : [0]).some(aside => [0.15, 0.5, 0.95].some(share => { const at = add([place[0], high * share, place[2]], times(this.side, aside * wide)), hit = seeing.hit(seeing.spot(at), this.visible, setting); return hit && hit.far < long(less(at, eye)) }))
      if (!hidden) return place.map(value => round(value))
    }
  }

  /** A free place near the middle of the picture, for somebody seen from here. */
  room(wide = 0.5) {
    const { stage: { camera, things }, seeing, side } = this, to = camera.looks_at
    const free = place => things.every(thing => isWall(thing) || Math.hypot(thing.at[0] - place[0], thing.at[1] - place[1]) > wide + (thing.size?.[0] ?? 0.4) / 2)
    const seen = place => { const [x, y] = seeing.spot([place[0], 1, place[1]]); return x > 0.08 && x < 0.92 && y > 0 && y < 1 && Math.hypot(place[0] - camera.at[0], place[1] - camera.at[1]) > 1.2 }
    const places = [0, 1, -1, 2, -2, 3, -3, 4].map(off => [round(to[0] + side[0] * off * 0.75), round(to[2] + side[2] * off * 0.75)])
    return places.find(place => free(place) && seen(place)) ?? places.find(free) ?? places[0]
  }

  /** A new wall closes the stage behind everything one looks at. Where one stands already, the next closes a side. */
  closing([wide, , deep]) {
    const [x, , z] = this.stage.camera.looks_at, to = [x, 0, z], { eye } = this.seeing.eyes, walls = this.standing.filter(one => isWall(one.thing))
    const things = this.standing.filter(one => !isWall(one.thing) && one.thing.shape !== 'solid').map(one => corners(one).map(corner => less([corner[0], 0, corner[2]], to)))
    const places = [this.ahead, times(this.side, -1), this.side].map(way => {
      const along = [way[2], 0, -way[0]], near = things.filter(all => all.some(off => Math.abs(dot(off, along)) < wide / 2 && dot(off, way) < 8))
      return add(to, times(way, Math.max(1.8, ...near.flat().map(off => dot(off, way) + deep / 2 + 0.05))))
    })
    const free = places.find(place => walls.every(wall => Math.hypot(wall.foot[0] - place[0], wall.foot[2] - place[2]) > 1) && long(less(place, [eye[0], 0, eye[2]])) > 0.5) ?? places[0]
    return [round(free[0]), round(free[2])]
  }

  /** A wall beside what one looks at closes that side, level with it so that its window lights it; any other stands behind it. */
  wall(at) {
    const { looks_at: to } = this.stage.camera, { side, ahead, facing } = this, off = [at[0] - to[0], 0, at[1] - to[2]], aside = dot(off, side)
    if (Math.abs(aside) < Math.max(0.6, Math.abs(dot(off, ahead)))) return { at, turn: around(facing) }
    return { at: [0, 2].map(axis => round(to[axis] + side[axis] * aside - ahead[axis] * 0.3)), turn: around(facing - Math.sign(aside) * 90) }
  }

  /** Whoever stands nearest to this place, up to so many metres away. */
  nearest([x, z], name = '', most = Infinity) {
    const away = ({ foot }) => Math.hypot(foot[0] - x, foot[2] - z)
    return this.standing.filter(one => one.figure && one.thing.name !== name && away(one) < most).sort((a, b) => away(a) - away(b))[0]
  }

  /** The turn of somebody who speaks to another, opened a little towards the camera so that one sees the face. */
  turnTo(from, to) {
    const direct = degrees(Math.atan2(to[0] - from[0], to[1] - from[1])), open = around(this.facing - direct)
    return around(Math.round(direct + clamp(open, -15, 15)))
  }

  /** Lower or higher: somebody seen whole from above stays in the middle, else the head stays where it was, so that from low down one looks up at them. */
  craned(height) {
    const { seeing, stage } = this, camera = { ...stage.camera, height }
    const main = this.standing.filter(one => one.figure).map(one => ({ one, spot: seeing.spot(joint(one, 'chest')) })).filter(({ spot }) => spot[2] > 0.3 && spot[0] > 0 && spot[0] < 1).sort((a, b) => Math.abs(a.spot[0] - 0.5) - Math.abs(b.spot[0] - 0.5))[0]?.one
    if (!main) return { height }
    const head = add(joint(main, 'head'), [0, 0.09 * main.thing.height, 0]), foot = [main.foot[0], soles(main), main.foot[2]]
    const above = Math.max(height, stage.camera.height) > head[1] && seeing.spot(foot)[1] < 1.02 && seeing.spot(head)[1] > -0.02
    const level = from => above ? (from.spot(head)[1] + from.spot(foot)[1]) / 2 : from.spot(head)[1]
    const was = level(seeing), wanted = above || was > 0.03 && was < 0.7 ? was : 0.12, far = Math.max(Math.hypot(camera.looks_at[0] - camera.at[0], camera.looks_at[2] - camera.at[1]), 0.3)
    const aimed = pitch => ({ ...camera, looks_at: [camera.looks_at[0], round(height + Math.tan(pitch) * far), camera.looks_at[2]] })
    let [low, high] = [-1.3, 1.3]
    for (let n = 0; n < 22; n++) { const middle = (low + high) / 2, from = new Seeing({ ...stage, camera: aimed(middle) }); if (from.spot(head)[2] > 0.05 ? level(from) < wanted : head[1] > height) low = middle; else high = middle }
    return { height, looks_at: aimed((low + high) / 2).looks_at }
  }

  /** Where these people have the head over the edge of the picture: the camera as far back as it takes to see it. */
  backFor(...names) {
    const heads = this.standing.filter(one => names.includes(one.thing.name)).map(one => add(joint(one, 'head'), [0, 0.09 * one.thing.height, 0])), { camera } = this.stage
    if (heads.every(head => this.seeing.spot(head)[1] > 0.02)) return null
    for (let by = 1.1; by < 3; by += 0.1) {
      const back = walked(by, camera)
      const from = new Seeing({ ...this.stage, camera: { ...camera, ...back } })
      if (heads.every(head => from.spot(head)[1] > 0.03)) return back
    }
    return null
  }

  /** The lamp goes to where its light falls through this window onto whoever stands nearest. From behind them it falls to their feet, where one sees it lie on the floor. */
  lampThrough(wall) {
    const [, tall, sill] = wall.thing.window, near = this.nearest([wall.foot[0], wall.foot[2]]), at = near ? joint(near, 'chest') : this.stage.camera.looks_at
    const from = outside(wall, [0, sill, 0]), off = [from[0] - at[0], 0, from[2] - at[2]], flat = Math.max(long(off), 0.3), behind = dot(unit(off), this.ahead) > 0.5
    const up = behind ? from[1] + tall / 2 - (near ? soles(near) : 0) : from[1] + tall * 0.8 - at[1]
    return { comes_from: Math.round(degrees(Math.atan2(off[0], off[2]))), height: Math.round(clamp(degrees(Math.atan2(up, flat)), 8, 65)) }
  }
}

/** The camera nearer to what it looks at, or farther from it. */
export function walked(by, { at, height, looks_at: to }) {
  const off = less([at[0], height, at[1]], to), far = long(off), share = clamp(far * by, 0.35, 35) / far
  return { at: [round(to[0] + off[0] * share), round(to[2] + off[2] * share)], height: round(Math.max(0.05, to[1] + off[1] * share)) }
}

/** Whether this wall stands between two places on the floor, or the second touches it. */
function shutOff(wall, from, to) {
  const [ax, az] = onPlan(wall, from), [bx, bz] = onPlan(wall, to), wide = wall.thing.size[0] / 2 + 0.05, deep = wall.thing.size[2] / 2 + 0.05
  if (Math.abs(bx) < wide && Math.abs(bz) < deep) return true
  if (az * bz >= 0) return false
  return Math.abs(ax + (bx - ax) * az / (az - bz)) < wide
}
