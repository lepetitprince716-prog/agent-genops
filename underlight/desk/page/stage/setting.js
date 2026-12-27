import { about, add, back, clamp, cross, less, long, radians, round, times, turn, unit } from './math.js'
import { Figure, reach } from './figure.js'
import { boxes, skin, topAt } from './shapes.js'
import { fetchSolid, inSize } from '../turntable/glb.js'

/** Where everything stands, as in `stage/setting.py`. Change both. */
const HAND = 0.062

export class Setting {
  /** `arrives` is called when a solid thing has been fetched. Until then a box of its size stands there. */
  constructor({ body, poses }, arrives = () => {}) { Object.assign(this, { body, poses, arrives, figures: new Map(), skins: new Map(), solids: new Map() }) }

  isPerson = thing => thing.shape === 'figure'
  turnsOf = thing => ({ ...this.poses[thing.pose].joints, ...thing.joints })
  sits = thing => this.poses[thing.pose]?.rests === 'seat'

  figure(thing) { return this.#kept(this.figures, JSON.stringify([thing.build, thing.height, this.turnsOf(thing)]), () => new Figure(this.body, thing.build, thing.height, this.turnsOf(thing))) }

  shape(thing) {
    const solid = thing.shape === 'solid' && this.#solid(thing.of)
    return this.#kept(this.skins, JSON.stringify([thing.shape, thing.size, thing.window, thing.of, Boolean(solid)]), () => solid ? inSize(solid, thing.size) : skin(thing.shape, thing.size, thing.window))
  }

  #solid(of) {
    if (!this.solids.has(of)) {
      this.solids.set(of, null)
      fetchSolid(of).then(solid => { this.solids.set(of, solid); this.arrives() }, () => {})
    }
    return this.solids.get(of)
  }

  #kept(where, key, make) {
    const known = where.get(key) ?? make()
    where.delete(key)
    where.set(key, known)
    if (where.size > 60) where.delete(where.keys().next().value)
    return known
  }

  /** Everything by its name: the thing, the place of its foot, its turn, and its figure. */
  placed(stage) {
    const found = new Map(), named = new Map(stage.things.map(thing => [thing.name.toLowerCase(), thing]))
    const place = (thing, asking) => {
      if (found.has(thing.name)) return found.get(thing.name)
      const below = thing.on && !asking.includes(thing.name) && named.get(thing.on.toLowerCase())
      const under = below && !this.isPerson(below) && below !== thing ? place(below, [...asking, thing.name]) : null
      const [x, z] = thing.at
      let level = under ? under.foot[1] + topAt(under.thing.shape, under.thing.size, inside(under, [x, under.foot[1], z])[2]) : 0
      level += thing.up ?? 0
      const one = { thing, frame: about(1, thing.turn), foot: [x, level, z] }
      if (this.isPerson(thing)) {
        one.figure = this.figure(thing)
        if (this.sits(thing) && level) {
          one.foot[1] = level - lowest(one.figure, one.figure.seat)
          one.figure = this.#feetOnFloor(thing, one.figure, one.foot[1])
        } else one.foot[1] = level - lowest(one.figure)
      }
      found.set(thing.name, one)
      return one
    }
    stage.things.forEach(thing => place(thing, []))
    return stage.things.map(thing => found.get(thing.name))
  }

  #feetOnFloor(thing, figure, foot) {
    const turns = {}
    for (const side of ['left', 'right']) {
      const ankle = figure.places[`${side}_foot`], deep = -(foot + ankle[1] - 0.045 * thing.height)
      if (deep > 0.005) Object.assign(turns, reach(figure, `${side}_foot`, add(ankle, [0, deep, 0])), { [`${side}_foot`]: [0, 0] })
    }
    return Object.keys(turns).length ? this.figure({ ...thing, joints: { ...thing.joints, ...turns } }) : figure
  }

  /** Bring a hand or a foot to a place on the stage. */
  hold(one, limb, to) {
    let turns = {}, figure = one.figure
    const target = inside(one, to)
    for (let n = 0; n < 3; n++) {
      turns = reach(figure, limb, target)
      figure = this.figure({ ...one.thing, joints: { ...one.thing.joints, ...turns } })
    }
    return turns
  }

  /** Somebody sits down on the edge they look away from; everything else goes where it was let go. */
  spotOn(thing, under, at) {
    if (!this.isPerson(thing) || !this.sits(thing)) return at
    const way = turn(about(1, thing.turn), [0, 0, 1]), local = turn(back(under.frame), way)
    const from = inside(under, [at[0], under.foot[1], at[1]])
    const edge = Math.min(...[0, 2].map(n => Math.abs(local[n]) < 1e-3 ? 99 : ((local[n] > 0 ? 1 : -1) * under.thing.size[n] / 2 - from[n]) / local[n]))
    const room = legRoom(this.figure(thing), thing.height), by = edge - room
    return edge > room + 0.3 * thing.height ? at : [round(at[0] + way[0] * by), round(at[1] + way[2] * by)]
  }
}

/** How far behind the edge somebody sits so that knees and heels hang free of it. */
function legRoom({ places }, height) {
  const nearest = name => Math.min(places[`left_${name}`][2], places[`right_${name}`][2])
  return clamp(Math.min(nearest('knee'), nearest('foot') - 0.03 * height) - 0.05 * height, 0.04 * height, 0.2 * height)
}

export const inside = (one, place) => turn(back(one.frame), less(place, one.foot))
export const outside = (one, place) => add(turn(one.frame, place), one.foot)
export const joint = (one, name) => outside(one, one.figure.places[name])

function lowest(figure, among) {
  let low = Infinity
  if (among) for (const n of among) low = Math.min(low, figure.points[n * 3 + 1])
  else for (let n = 1; n < figure.points.length; n += 3) low = Math.min(low, figure.points[n])
  return low
}

/** The camera's place, and its right, up and ahead. */
export function view({ at, height, looks_at }) {
  const eye = [at[0], height, at[1]]
  let ahead = unit(less(looks_at, eye))
  if (Math.abs(ahead[1]) > 0.999) ahead = unit([0, ahead[1], -0.045])
  const right = unit(cross(ahead, [0, 1, 0]))
  return { eye, right, up: cross(right, ahead), ahead }
}

/** What the camera stands inside, as `around_camera` in `stage/aiming.py`. It is not drawn, unless something else is in there too. */
export function aroundCamera({ camera }, standing) {
  const { eye } = view(camera), middle = one => one.figure ? joint(one, 'chest') : add(one.foot, [0, one.thing.size[1] / 2, 0])
  return standing.filter(one => !one.figure && within(one, eye, 0.08) && !standing.some(other => other !== one && within(one, middle(other), -0.02)))
}

function within(one, place, beyond) {
  const [x, y, z] = inside(one, place), { shape, size, window } = one.thing
  return shape !== 'solid' && boxes(shape, size, window).some(box => Math.abs(x - box[0]) < box[3] / 2 + beyond && y - box[1] > -beyond && y - box[1] < box[4] + beyond && Math.abs(z - box[2]) < box[5] / 2 + beyond)
}

export const zoomOf = stage => stage.camera.lens / 36 * Math.max(...stage.size)
export const looksFrom = ({ at, looks_at }) => Math.atan2(at[0] - looks_at[0], at[1] - looks_at[2]) * 180 / Math.PI

export function lampWay({ comes_from, height }) {
  const [a, b] = [radians(comes_from), radians(height)]
  return [Math.sin(a) * Math.cos(b), Math.sin(b), Math.cos(a) * Math.cos(b)]
}

export { HAND, clamp, long, times }
