const hex = value => `#${value.toString(16).padStart(6, '0')}`
const number = colour => parseInt(colour.slice(1), 16)

async function picture(address) {
  const answer = await fetch(address)
  if (!answer.ok) throw new Error(`${address}: ${answer.status}`)
  return createImageBitmap(await answer.blob(), { colorSpaceConversion: 'none', premultiplyAlpha: 'none' })
}

function numbers(bitmap) {
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height)
  const context = canvas.getContext('2d', { willReadFrequently: true })
  context.drawImage(bitmap, 0, 0)
  const { data } = context.getImageData(0, 0, bitmap.width, bitmap.height)
  const found = new Uint32Array(bitmap.width * bitmap.height)
  for (let place = 0, from = 0; place < found.length; place++, from += 4) found[place] = data[from] << 16 | data[from + 1] << 8 | data[from + 2]
  return found
}

/** The areas of a drawing with their colours, painted into a canvas under the lines. */
export class Areas {
  static async open(canvas, { areas, lines, shade, colours }) {
    const [codes, ink, dark] = await Promise.all([picture(areas), picture(lines), shade ? picture(shade) : null])
    return new Areas(canvas, codes, ink, dark, colours)
  }

  constructor(canvas, codes, ink, dark, colours) {
    this.width = canvas.width = codes.width
    this.height = canvas.height = codes.height
    this.numbers = numbers(codes)
    this.ink = ink
    this.dark = dark
    this.first = Uint32Array.from([0, ...colours.map(number)])
    this.now = this.first.slice()
    this.done = []
    this.under = 0
    this.context = canvas.getContext('2d')
    this.flats = new OffscreenCanvas(this.width, this.height)
    this.pixels = new ImageData(this.width, this.height)
    this.shares = new Uint32Array(this.now.length)
    for (const one of this.numbers) this.shares[one]++
    this.draw()
  }

  get count() { return this.now.length - 1 }
  get steps() { return this.done.length - 1 }
  get canUndo() { return this.done.length > 0 }
  get changed() { return this.now.some((value, place) => value !== this.first[place]) }

  at(x, y) {
    if (x < 0 || y < 0 || x >= 1 || y >= 1) return 0
    return this.numbers[Math.floor(y * this.height) * this.width + Math.floor(x * this.width)]
  }

  colour(one) { return hex(this.now[one]) }

  having(colour) {
    const wanted = number(colour)
    return [...this.now.keys()].filter(one => one && this.now[one] === wanted)
  }

  /** Every colour once, the one that covers most first. */
  chart() {
    const total = new Map()
    for (let one = 1; one < this.now.length; one++) total.set(this.now[one], (total.get(this.now[one]) ?? 0) + this.shares[one])
    return [...total].sort((a, b) => b[1] - a[1]).map(([value]) => hex(value))
  }

  /** `into` joins this to an earlier step, so that one stroke of the hand is undone at once. */
  paint(which, colour, into = null) {
    const step = into === null ? new Map() : this.done[into]
    for (const one of which) {
      if (!step.has(one)) step.set(one, this.now[one])
      this.now[one] = number(colour)
    }
    if (into === null) this.done.push(step)
    this.draw()
  }

  undo() {
    for (const [one, value] of this.done.pop() ?? []) this.now[one] = value
    this.draw()
  }

  /** What changed, by the colour it had where all of that colour changed alike, else by the number of the area. */
  told() {
    const said = {}
    const alike = new Map()
    for (let one = 1; one < this.now.length; one++) {
      const was = this.first[one]
      if (!alike.has(was)) alike.set(was, this.now[one])
      else if (alike.get(was) !== this.now[one]) alike.set(was, null)
    }
    for (const [was, value] of alike) if (value !== null && value !== was) said[hex(was)] = hex(value)
    for (let one = 1; one < this.now.length; one++) if (alike.get(this.first[one]) === null && this.now[one] !== this.first[one]) said[one] = hex(this.now[one])
    return said
  }

  hover(one) {
    if (one === this.under) return
    this.under = one
    this.draw()
  }

  draw() {
    this.due ??= requestAnimationFrame(() => { this.due = undefined; this.paintNow() })
  }

  paintNow() {
    const { numbers, now, context, under, width, height } = this
    const out = new Uint32Array(this.pixels.data.buffer)
    const packed = now.map((value, one) => {
      const [red, green, blue] = [value >> 16, value >> 8 & 255, value & 255].map(part => one && one === under ? Math.round(part + ((part > 150 ? 60 : 255) - part) * 0.22) : part)
      return (255 << 24 | blue << 16 | green << 8 | red) >>> 0
    })
    for (let place = 0; place < numbers.length; place++) out[place] = packed[numbers[place]]
    this.flats.getContext('2d').putImageData(this.pixels, 0, 0)
    context.globalCompositeOperation = 'source-over'
    context.drawImage(this.flats, 0, 0)
    if (this.dark) {
      const half = this.dark.height / 2
      context.globalCompositeOperation = 'multiply'
      context.drawImage(this.dark, 0, 0, width, half, 0, 0, width, height)
      context.globalCompositeOperation = 'screen'
      context.drawImage(this.dark, 0, half, width, half, 0, 0, width, height)
      context.globalCompositeOperation = 'source-over'
    }
    context.drawImage(this.ink, 0, 0)
  }
}
