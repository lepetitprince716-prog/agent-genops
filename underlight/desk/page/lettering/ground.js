const channel = value => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
export const luminance = hex => {
  const [r, g, b] = [1, 3, 5].map(at => channel(parseInt(hex.slice(at, at + 2), 16) / 255))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const hue = hex => {
  const [r, g, b] = [1, 3, 5].map(at => parseInt(hex.slice(at, at + 2), 16))
  return (Math.atan2(Math.sqrt(3) * (g - b), 2 * r - g - b) * 180 / Math.PI + 360) % 360
}
const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
const partsOf = hex => [1, 3, 5].map(at => parseInt(hex.slice(at, at + 2), 16))
const hexOf = parts => `#${parts.map(part => Math.round(part).toString(16).padStart(2, '0')).join('')}`

/** An orange or a yellow that is made darker is a brown, and no longer the colour one saw. */
const browns = hex => hue(hex) > 8 && hue(hex) < 62

/** Lighter by so much: as bright as the colour can be first, white only after that, or it turns pale. */
function lifted(parts, share) {
  const full = 255 / Math.max(...parts, 1), bright = Math.min(full, 1 + 1.5 * share), white = Math.max(0, share - (full - 1) / 1.5)
  return parts.map(part => part * bright * (1 - white) + 255 * white)
}

/** The picture's colours as papers, each as much darker or lighter as small letters on it need, those first that need the least. */
export function papers({ own, tones = [], light, dark }) {
  const found = [...own.slice(0, 4), ...tones].map(({ ink, strength }) => {
    // a weak brown or ochre is neither a colour nor a quiet tone
    const parts = partsOf(ink), dull = strength >= 0.085 ? 0 : strength > 0.055 ? 0.7 : strength > 0.035 ? 0.1 : 0.4
    return [[light, browns(ink) ? 4 : 1, share => parts.map(part => part * (1 - share))], [dark, 1.6, share => lifted(parts, share)]].map(([letters, price, made]) => {
      for (let share = 0; share < 1; share += 0.05) {
        const paper = hexOf(made(share))
        if (ratio(luminance(paper), luminance(letters)) >= 7.2) return { paper, cost: share * price + dull }
      }
      return { paper: dark, cost: 9 }
    }).reduce((best, one) => one.cost < best.cost ? one : best)
  })
  return found.sort((a, b) => a.cost - b.cost).map(one => one.paper).filter((paper, n, all) => !all.slice(0, n).some(other => alike(other, paper))).slice(0, 3)
}

/** Paper for a frame: nearly white, with only a breath of the picture's colour. */
export const framing = ({ paper }) => hexOf(partsOf(paper).map((part, n) => part * 0.4 + [247, 244, 237][n] * 0.6))

/** Two papers that nobody tells apart at a glance. Pale ones are told apart sooner than dark ones. */
export function alike(a, b) {
  if (!a || !b) return a === b
  const [one, other] = [partsOf(a), partsOf(b)], pale = Math.min(...one, ...other) > 170
  return Math.hypot(...one.map((part, n) => part - other[n])) < (pale ? 35 : 60)
}

/** The contrast a title and the small lines need. */
const PRINT = { title: 4.5, small: 7 }
/** Over a picture letters are set large, date and place too, so they are read with less. */
const LARGE = { title: 3.4, small: 4 }
/** Letters with many strokes are thinner at the same size. */
const DENSE = { title: 4.5, small: 4.5 }, HEAVY = { title: 3.4, small: 4.5 }

/** With a small light in the dark among its own colours, before all others. */
const shining = new WeakMap()
export function lit(scene) {
  if (!scene.inks.glow) return scene
  if (!shining.has(scene)) shining.set(scene, { ...scene, inks: { ...scene.inks, glow: null, own: [scene.inks.glow, ...scene.inks.own] } })
  return shining.get(scene)
}

/** What lies under the letters: how busy it is, how light, and whether it is what the picture is about. */
export class Ground {
  constructor(scene, { paper = '', canvas = [1000, scene.tall], behind = false, at = [0, 0], dense = false, heavy = false } = {}) {
    if (dense) scene = lit(scene)
    Object.assign(this, { scene, paper, canvas, behind, at, dense, least: paper ? PRINT : dense ? heavy ? HEAVY : DENSE : LARGE })
    const { grid } = scene
    scene.sums ??= Object.fromEntries(['rough', 'figure', 'low', 'high', 'cutout'].filter(name => grid[name]).map(name => [name, summed(grid[name], grid.columns, grid.rows)]))
    scene.solid ??= summed(grid.figure.map(value => (value > 0.42 ? 1 : 0)), grid.columns, grid.rows)
    this.lights = [luminance(scene.inks.light), luminance(scene.inks.dark)]
  }

  cells([left, top, right, bottom]) {
    const { columns, rows } = this.scene.grid
    const x0 = Math.min(columns - 1, Math.max(0, Math.floor(left / 1000 * columns))), x1 = Math.min(columns, Math.max(x0 + 1, Math.ceil(right / 1000 * columns)))
    const y0 = Math.min(rows - 1, Math.max(0, Math.floor(top / this.scene.tall * rows))), y1 = Math.min(rows, Math.max(y0 + 1, Math.ceil(bottom / this.scene.tall * rows)))
    return [x0, y0, x1, y1]
  }

  /** The box as the picture counts, or nothing when it lies on the paper beside it. */
  onPicture([left, top, right, bottom]) {
    const [x, y] = this.at
    return left - x < 1000 && top - y < this.scene.tall && right > x && bottom > y ? [left - x, top - y, right - x, bottom - y] : null
  }

  mean(sums, [x0, y0, x1, y1]) {
    const wide = this.scene.grid.columns + 1
    return (sums[y1 * wide + x1] - sums[y0 * wide + x1] - sums[y1 * wide + x0] + sums[y0 * wide + x0]) / ((x1 - x0) * (y1 - y0))
  }

  needs(block) {
    return block.role === 'title' ? this.least.title : this.least.small
  }

  judge(blocks, weight = 0.6) {
    const { sums, solid, tall, clear } = this.scene, [wide, high] = this.canvas
    const air = 0.16 * Math.sqrt(wide * tall) / 10
    let cost = 0, hidden = 0
    const all = []
    for (const block of blocks) {
      const title = block.role === 'title', total = block.boxes.reduce((sum, box) => sum + (box[2] - box[0]) * (box[3] - box[1]), 0) || 1
      for (const box of block.boxes) {
        if (box[0] < 4 || box[1] < 4 || box[2] > wide - 4 || box[3] > high - 4) cost += 40
        for (const other of all) if (Math.min(box[2], other.box[2]) - Math.max(box[0], other.box[0]) > -air && Math.min(box[3], other.box[3]) - Math.max(box[1], other.box[1]) > -(title || other.block.role === 'title' ? air : 4) && other.block !== block) cost += 40
        all.push({ box, block })
        const seen = this.onPicture(box)
        if (!seen) continue
        const share = (box[2] - box[0]) * (box[3] - box[1]) / total * (title ? 1 : 0.7), cells = this.cells(seen)
        if (this.behind && title) {
          const covered = this.mean(sums.cutout, cells)
          hidden = Math.max(hidden, covered)
          cost += 14 * Math.max(0, covered - 0.22)
          continue
        }
        const figure = this.mean(sums.figure, cells), covered = this.mean(solid, cells)
        for (const [left, top, right, bottom] of clear) if (Math.min(seen[2], right) > Math.max(seen[0], left) && Math.min(seen[3], bottom) > Math.max(seen[1], top)) cost += 25
        const [left, top, right, bottom] = seen, far = 2 * air, near = this.cells([left - far, top - far, right + far, bottom + far])
        // a small figure under a long line would get lost in the mean
        cost += Math.min(5, 0.8 * this.mean(solid, near) * (near[2] - near[0]) * (near[3] - near[1])) + 9 * Math.max(0, covered - 0.05) + share * (3.4 * figure + 16 * covered + (title ? 13 * (1.25 - weight) : 11) * this.mean(sums.rough, cells))
        const under = Math.max((this.lights[0] + 0.05) / (this.mean(sums.high, cells) + 0.05), (this.mean(sums.low, cells) + 0.05) / (this.lights[1] + 0.05))
        cost += share * 2.2 * Math.max(0, Math.log2(this.needs(block) * 1.25 / under))
      }
    }
    // A figure that hides nothing stands in front of nothing.
    return cost + (this.behind ? 8 * Math.max(0, 0.2 - hidden) : 0)
  }

  /** How busy the picture is under these letters, but for a tenth of the cells: a clear sky has less than 0.01, grass or a street more than 0.04. */
  unrest(boxes) {
    const { grid } = this.scene, found = []
    for (const box of boxes) {
      const [x0, y0, x1, y1] = this.cells(box)
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) found.push(grid.rough[y * grid.columns + x])
    }
    return found.sort((a, b) => a - b)[Math.floor(found.length * 0.9)]
  }

  /** The weakest contrast an ink has under these letters, but for a tenth of the cells. With a `share` of one half it is what most of the letters have. */
  contrast(ink, boxes, share = 0.12) {
    const value = luminance(ink), { grid } = this.scene
    let worst = Infinity
    for (const box of boxes) {
      const seen = this.onPicture(box)
      if (!seen) { worst = Math.min(worst, ratio(value, luminance(this.paper))); continue }
      const [x0, y0, x1, y1] = this.cells(seen), own = []
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
        const cell = y * grid.columns + x
        own.push(Math.min(ratio(value, grid.low[cell]), ratio(value, grid.high[cell])))
      }
      own.sort((a, b) => a - b)
      worst = Math.min(worst, own[Math.floor(own.length * share)])
    }
    return worst
  }

  /** The title takes the picture's own strongest colour that can be read there; the small texts take what reads best. */
  ink(blocks) {
    const { least } = this, { inks } = this.scene, plain = [inks.light, inks.dark]
    // where neither can be read everywhere, the one that most of the letters stand out in: a small light spot must not turn a line on a dark sky dark
    const best = boxes => {
      const both = plain.map(ink => ({ ink, value: this.contrast(ink, boxes), most: this.contrast(ink, boxes, 0.5) })), poor = both.every(one => one.value < 3)
      return both.sort((a, b) => poor ? b.most - a.most : b.value - a.value)[0]
    }
    const title = blocks.find(block => block.role === 'title')
    const clear = one => (this.paper ? Math.sqrt(one.strength) : one.strength) * Math.min(one.value, 6)
    const own = inks.own.filter(one => one.strength > 0.085 && this.goes(one.ink)).map(one => this.readable(one, title.boxes)).filter(Boolean)
    title.ink = (own.sort((a, b) => clear(b) - clear(a))[0] ?? best(title.boxes)).ink
    const small = blocks.filter(block => block !== title), every = small.flatMap(block => block.boxes)
    // under a light title of Han, kana or Hangul on a picture a dark line looks like a mistake
    const kin = !this.paper && this.dense && plain.find(ink => luminance(ink) > 0.35 === luminance(title.ink) > 0.35)
    // one ink for all of them is calmer than the last bit of contrast
    const whole = !this.paper && plain.includes(title.ink) ? { ink: title.ink } : kin && this.contrast(kin, every) >= 2.8 ? { ink: kin } : best(every)
    for (const block of small) {
      const same = this.contrast(title.ink, block.boxes)
      block.ink = same >= least.small && block.voice === title.voice ? title.ink : whole.ink
    }
  }

  /** Two colours of the picture shout at each other, as green on red does. On coloured paper only one of the same family is a letter's colour. */
  goes(ink) {
    const { inks } = this.scene
    if (!this.paper || [inks.light, inks.dark, inks.paper].includes(this.paper)) return true
    const apart = Math.abs(hue(ink) - hue(this.paper))
    return Math.min(apart, 360 - apart) < 45
  }

  /** A colour of the picture, made darker or lighter until the title can be read in it, as long as it stays that colour: an orange title soon turns brown. */
  readable(own, boxes) {
    const parts = partsOf(own.ink)
    for (const share of [0, 0.1, 0.2, 0.3, 0.4]) for (const lighter of [false, true]) {
      if (!lighter && share > 0.2 && browns(own.ink)) continue
      const ink = hexOf(lighter ? lifted(parts, share) : parts.map(part => part * (1 - share)))
      const value = this.contrast(ink, boxes)
      if (value >= this.least.title) return { ...own, ink, value, strength: own.strength * (1 - share / 2) }
    }
    return null
  }

  pale(blocks) {
    return blocks.reduce((sum, block) => sum + 4 * Math.max(0, Math.log2(this.needs(block) / this.contrast(block.ink, block.boxes))), 0)
  }
}

function summed(values, columns, rows) {
  const wide = columns + 1, sums = new Float64Array(wide * (rows + 1))
  for (let y = 0; y < rows; y++) for (let x = 0, line = 0; x < columns; x++) {
    line += values[y * columns + x]
    sums[(y + 1) * wide + x + 1] = sums[y * wide + x + 1] + line
  }
  return sums
}
