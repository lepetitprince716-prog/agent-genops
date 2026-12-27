import { add, dot, less, times, turn, unit } from './math.js'
import { inside, outside, view, zoomOf } from './setting.js'

/** From a place in the picture into the stage and back. Places in the picture are shares, 0 to 1. */
export class Seeing {
  constructor(stage) {
    this.eyes = view(stage.camera)
    this.zoom = zoomOf(stage)
    this.size = stage.size
  }

  way([x, y]) {
    const { right, up, ahead } = this.eyes
    return unit(add(ahead, add(times(right, (x - 0.5) * this.size[0] / this.zoom), times(up, (0.5 - y) * this.size[1] / this.zoom))))
  }

  /** `[x, y, metres ahead]` */
  spot(place) {
    const { eye, right, up, ahead } = this.eyes, off = less(place, eye), far = dot(off, ahead)
    const by = this.zoom / Math.max(far, 1e-3)
    return [0.5 + dot(off, right) * by / this.size[0], 0.5 - dot(off, up) * by / this.size[1], far]
  }

  /** Where the look through this place meets the level `high`, or null when it goes over it. */
  onLevel(at, high) {
    const way = this.way(at), { eye } = this.eyes
    if (Math.abs(way[1]) < 1e-4) return null
    const far = (high - eye[1]) / way[1]
    return far > 0 && far < 45 ? add(eye, times(way, far)) : null
  }

  /** The place under the pointer that is as far away as `beside`. */
  facing(at, beside) {
    const way = this.way(at), { eye, ahead } = this.eyes
    return add(eye, times(way, dot(less(beside, eye), ahead) / dot(way, ahead)))
  }

  /** How much of the picture the box around a thing takes. */
  share(one, setting) {
    const { points } = one.figure ?? setting.shape(one.thing), across = [1, 0], down = [1, 0]
    for (let n = 0; n < points.length; n += 3) {
      const [x, y, far] = this.spot(outside(one, [points[n], points[n + 1], points[n + 2]]))
      if (far < 0.05) return 1
      for (const [side, at] of [[across, x], [down, y]]) { side[0] = Math.min(side[0], Math.max(at, 0)); side[1] = Math.max(side[1], Math.min(at, 1)) }
    }
    return Math.max(across[1] - across[0], 0) * Math.max(down[1] - down[0], 0)
  }

  /** The nearest thing under a place. */
  hit(at, placed, setting) {
    const way = this.way(at)
    let nearest = null
    for (const one of placed) {
      const skin = one.figure ?? setting.shape(one.thing), from = inside(one, this.eyes.eye), to = turn([one.frame[0], one.frame[3], one.frame[6], one.frame[1], one.frame[4], one.frame[7], one.frame[2], one.frame[5], one.frame[8]], way)
      const far = through(skin, from, to)
      if (far && (!nearest || far < nearest.far)) nearest = { one, far, place: add(this.eyes.eye, times(way, far)) }
    }
    return nearest
  }
}

function through({ points, faces }, from, way) {
  let nearest = 0
  for (let n = 0; n < faces.length; n += 3) {
    const a = faces[n] * 3, b = faces[n + 1] * 3, c = faces[n + 2] * 3
    const ux = points[b] - points[a], uy = points[b + 1] - points[a + 1], uz = points[b + 2] - points[a + 2], vx = points[c] - points[a], vy = points[c + 1] - points[a + 1], vz = points[c + 2] - points[a + 2]
    const px = way[1] * vz - way[2] * vy, py = way[2] * vx - way[0] * vz, pz = way[0] * vy - way[1] * vx, whole = ux * px + uy * py + uz * pz
    if (Math.abs(whole) < 1e-12) continue
    const sx = from[0] - points[a], sy = from[1] - points[a + 1], sz = from[2] - points[a + 2], first = (sx * px + sy * py + sz * pz) / whole
    if (first < 0 || first > 1) continue
    const qx = sy * uz - sz * uy, qy = sz * ux - sx * uz, qz = sx * uy - sy * ux, second = (way[0] * qx + way[1] * qy + way[2] * qz) / whole
    if (second < 0 || first + second > 1) continue
    const far = (vx * qx + vy * qy + vz * qz) / whole
    if (far > 0.05 && (!nearest || far < nearest)) nearest = far
  }
  return nearest
}
