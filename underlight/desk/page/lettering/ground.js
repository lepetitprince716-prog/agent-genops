const channel = value => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4)
export const luminance = hex => {
  const [r, g, b] = [1, 3, 5].map(at => channel(parseInt(hex.slice(at, at + 2), 16) / 255))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const ratio = (a, b) => (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
const needs = block => (block.role === 'title' ? 3.2 : 4.6)

/** What lies under the letters: how busy it is, how light, and whether it is what the picture is about. */
export class Ground {
  constructor(scene, { paper = '', canvas = [1000, scene.tall], behind = false } = {}) {
    Object.assign(this, { scene, paper, canvas, behind, at: [0, 0] })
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

  mean(sums, [x0, y0, x1, y1]) {
    const wide = this.scene.grid.columns + 1
    return (sums[y1 * wide + x1] - sums[y0 * wide + x1] - sums[y1 * wide + x0] + sums[y0 * wide + x0]) / ((x1 - x0) * (y1 - y0))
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
        if (box[1] >= tall || box[0] >= 1000) continue
        const share = (box[2] - box[0]) * (box[3] - box[1]) / total * (title ? 1 : 0.7), cells = this.cells(box)
        if (this.behind && title) {
          const covered = this.mean(sums.cutout, cells)
          hidden = Math.max(hidden, covered)
          cost += 14 * Math.max(0, covered - 0.22)
          continue
        }
        const figure = this.mean(sums.figure, cells), covered = this.mean(solid, cells)
        for (const [left, top, right, bottom] of clear) if (Math.min(box[2], right) > Math.max(box[0], left) && Math.min(box[3], bottom) > Math.max(box[1], top)) cost += 25
        cost += 9 * Math.max(0, covered - 0.05) + share * (3.4 * figure + 16 * covered + (title ? 13 * (1.25 - weight) : 11) * this.mean(sums.rough, cells))
        const under = Math.max((this.lights[0] + 0.05) / (this.mean(sums.high, cells) + 0.05), (this.mean(sums.low, cells) + 0.05) / (this.lights[1] + 0.05))
        cost += share * 2.2 * Math.max(0, Math.log2(needs(block) * 1.25 / under))
      }
    }
    // A figure that hides nothing stands in front of nothing.
    return cost + (this.behind ? 8 * Math.max(0, 0.2 - hidden) : 0)
  }

  /** The weakest contrast an ink has under these letters, but for a tenth of the cells. */
  contrast(ink, boxes) {
    const value = luminance(ink), { grid, tall } = this.scene, found = []
    let worst = Infinity
    for (const box of boxes) {
      if (box[1] >= tall || box[0] >= 1000) { worst = Math.min(worst, ratio(value, luminance(this.paper))); continue }
      const [x0, y0, x1, y1] = this.cells(box), own = []
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) {
        const cell = y * grid.columns + x
        own.push(Math.min(ratio(value, grid.low[cell]), ratio(value, grid.high[cell])))
      }
      own.sort((a, b) => a - b)
      worst = Math.min(worst, own[Math.floor(own.length * 0.12)])
    }
    return worst
  }

  /** The title takes the picture's own strongest colour that can be read there; the small texts take what reads best. */
  ink(blocks) {
    const { inks } = this.scene, plain = [inks.light, inks.dark]
    const best = boxes => plain.map(ink => ({ ink, value: this.contrast(ink, boxes) })).sort((a, b) => b.value - a.value)[0]
    const title = blocks.find(block => block.role === 'title')
    const own = inks.own.map(one => ({ ...one, value: this.contrast(one.ink, title.boxes) })).filter(one => one.value >= 3 && one.strength > 0.085)
    title.ink = (own.sort((a, b) => b.strength * Math.min(b.value, 6) - a.strength * Math.min(a.value, 6))[0] ?? best(title.boxes)).ink
    const small = blocks.filter(block => block !== title), whole = best(small.flatMap(block => block.boxes))
    for (const block of small) {
      const same = this.contrast(title.ink, block.boxes)
      block.ink = same >= 5.5 && block.voice === title.voice ? title.ink : whole.value >= 4 ? whole.ink : best(block.boxes).ink
    }
  }

  pale(blocks) {
    return blocks.reduce((sum, block) => sum + 1.6 * Math.max(0, Math.log2(needs(block) / this.contrast(block.ink, block.boxes))), 0)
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
