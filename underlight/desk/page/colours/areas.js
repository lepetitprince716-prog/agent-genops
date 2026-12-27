const hex = value => `#${value.toString(16).padStart(6, '0')}`
const number = colour => parseInt(colour.slice(1), 16)

/** Eyes and fingers bring up to eleven small areas together. */
const SLIVERS = 12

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
    this.ink = ink
    this.dark = dark
    this.first = Uint32Array.from([0, ...colours.map(number)])
    this.lay(codes)
    this.now = this.first.slice()
    this.done = []
    this.under = 0
    this.hand = 0
    this.line = null
    this.context = canvas.getContext('2d')
    this.flats = new OffscreenCanvas(this.width, this.height)
    this.pixels = new ImageData(this.width, this.height)
    this.draw()
  }

  lay(codes) {
    this.numbers = numbers(codes)
    this.shares = new Uint32Array(this.first.length)
    for (const one of this.numbers) this.shares[one]++
  }

  /** The same drawing after an opening was closed. A new area begins with the colour its larger half has now. */
  async divide({ areas, colours }) {
    const before = this.numbers, codes = await picture(areas)
    const [first, now] = [new Uint32Array(colours.length + 1), new Uint32Array(colours.length + 1)]
    first.set([0, ...colours.map(number)])
    now.set(this.now)
    this.first = first
    this.lay(codes)
    for (let place = 0; place < before.length; place++) if (this.numbers[place] >= this.now.length) now[this.numbers[place]] = this.now[before[place]]
    this.now = now
    this.draw()
  }

  /** Whether an area takes in the paper although lines stand around this point: its outline is open somewhere. */
  leaks(x, y) {
    const { numbers, width, height } = this, one = this.at(x, y)
    if (this.shares[one] < numbers.length * 0.2) return false
    this.cover ??= this.coverOfInk()
    const rays = 24
    let shut = 0
    for (let ray = 0; ray < rays; ray++) {
      const across = Math.cos(ray / rays * 2 * Math.PI), down = Math.sin(ray / rays * 2 * Math.PI)
      for (let step = 1; ; step++) {
        const column = Math.round(x * width + across * step), row = Math.round(y * height + down * step)
        if (column < 0 || row < 0 || column >= width || row >= height) break
        const place = row * width + column
        if (this.cover[place * 4 + 3] > 90 || numbers[place] !== one) { shut++; break }
      }
    }
    return shut >= rays * 0.75 && this.touchesRim(one)
  }

  touchesRim(one) {
    const { numbers, width, height } = this
    let rim = 0
    for (let column = 0; column < width; column++) rim += (numbers[column] === one) + (numbers[numbers.length - 1 - column] === one)
    for (let row = 0; row < height; row++) rim += (numbers[row * width] === one) + (numbers[row * width + width - 1] === one)
    return rim > (width + height) * 0.2
  }

  coverOfInk() {
    const context = new OffscreenCanvas(this.width, this.height).getContext('2d')
    context.drawImage(this.ink, 0, 0)
    return context.getImageData(0, 0, this.width, this.height).data
  }

  get count() { return this.now.length - 1 }
  get steps() { return this.done.length - 1 }
  get canUndo() { return this.done.length > 0 }
  get changed() { return this.now.some((value, place) => value !== this.first[place]) }

  at(x, y) {
    if (x < 0 || y < 0 || x >= 1 || y >= 1) return 0
    return this.numbers[Math.floor(y * this.height) * this.width + Math.floor(x * this.width)]
  }

  /** What a touch at this point means. Shading in pencil cuts a coat into hundreds of slivers, and nobody means a single one of them: there it is all that lie under the fingertip. */
  around(x, y) {
    const { numbers, width, height } = this, one = this.at(x, y), least = numbers.length * 0.002
    if (!one || this.shares[one] >= least) return one ? [one] : []
    const reach = Math.round(Math.max(width, height) * 0.022), step = Math.max(1, Math.round(reach / 16)), found = new Set([one])
    for (let down = -reach; down <= reach; down += step) for (let across = -reach; across <= reach; across += step) {
      const column = Math.floor(x * width) + across, row = Math.floor(y * height) + down
      if (across * across + down * down > reach * reach || column < 0 || row < 0 || column >= width || row >= height) continue
      const other = numbers[row * width + column]
      if (other && this.shares[other] < least) found.add(other)
    }
    return found.size < SLIVERS ? [one] : [...found]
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

  /** What a touch would do shows before it: the area under the pointer takes some of the colour in the hand. */
  hover(one, colour = '') {
    const hand = colour && number(colour)
    if (one === this.under && hand === this.hand) return
    Object.assign(this, { under: one, hand })
    this.draw()
  }

  draw() {
    this.due ??= requestAnimationFrame(() => { this.due = undefined; this.paintNow() })
  }

  paintNow() {
    const { numbers, now, context, under, hand, width, height } = this
    const out = new Uint32Array(this.pixels.data.buffer)
    const packed = now.map((value, one) => {
      const [red, green, blue] = [16, 8, 0].map(bits => { const part = value >> bits & 255; return one && one === under ? Math.round(part + ((hand >> bits & 255) - part) * 0.4) : part })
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
    if (this.line?.length > 1) {
      context.beginPath()
      for (const [x, y] of this.line) context.lineTo(x * width, y * height)
      Object.assign(context, { lineCap: 'round', lineJoin: 'round', strokeStyle: '#2F6FD6', lineWidth: Math.max(width, height) / 220 })
      context.stroke()
    }
  }
}
