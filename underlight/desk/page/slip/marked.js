const LONGEST_SIDE = 2048
const PENCIL = '#D8322B'

/** What the person marked. The strokes are kept as shares of the picture; `mask` is the place they mark, in the picture's own pixels. */
export class Marked {
  strokes = []

  constructor(width, height) {
    const scale = Math.min(1, LONGEST_SIDE / Math.max(width, height))
    this.mask = Object.assign(document.createElement('canvas'), { width: Math.round(width * scale), height: Math.round(height * scale) })
    this.any = false
  }

  begin(tool, point) {
    const stroke = { tool, points: [point] }
    this.strokes.push(stroke)
    this.fill()
    return stroke
  }

  end() {
    this.fill()
  }

  undo() {
    this.strokes.pop()
    this.fill()
  }

  /** For a keyboard: a box that is moved, or with `grow` made larger and smaller. */
  box(way, grow) {
    let box = this.strokes.at(-1)
    if (box?.tool !== 'box' || !way) this.strokes.push(box = { tool: 'box', left: 0.35, top: 0.35, right: 0.65, bottom: 0.65 })
    if (way) {
      const [across, down] = way.map(step => step * 0.02)
      const right = Math.min(1, Math.max(box.right + across, grow ? box.left + 0.02 : box.right - box.left))
      const bottom = Math.min(1, Math.max(box.bottom + down, grow ? box.top + 0.02 : box.bottom - box.top))
      if (!grow) Object.assign(box, { left: right - (box.right - box.left), top: bottom - (box.bottom - box.top) })
      Object.assign(box, { right, bottom })
    }
    this.fill()
  }

  fill() {
    const { width, height } = this.mask
    const brush = this.mask.getContext('2d', { willReadFrequently: true })
    brush.globalCompositeOperation = 'source-over'
    brush.clearRect(0, 0, width, height)
    for (const stroke of this.strokes) {
      brush.globalCompositeOperation = stroke.tool === 'eraser' ? 'destination-out' : 'source-over'
      brush.fillStyle = brush.strokeStyle = '#fff'
      if (stroke.tool === 'box') brush.fillRect(stroke.left * width, stroke.top * height, (stroke.right - stroke.left) * width, (stroke.bottom - stroke.top) * height)
      else if (stroke.tool === 'pencil' && goesRound(stroke.points, width / height)) {
        brush.fill(outline(stroke.points, width, height), 'nonzero')
        line(brush, stroke.points, width, height, 0.006)
      } else line(brush, stroke.points, width, height, 0.045)
    }
    const { data } = brush.getImageData(0, 0, width, height)
    this.any = false
    for (let place = 3; place < data.length; place += 4) if (data[place] > 127) { this.any = true; break }
  }

  /** The paper with light under the marked place, and the pencil on it. The light is the very mask that is sent. `thick` is the share of the picture a line takes. */
  show(canvas, colour, lead = PENCIL, thick = 0.005) {
    const { width, height } = canvas
    const brush = canvas.getContext('2d')
    const under = this.#light ??= document.createElement('canvas')
    Object.assign(under, { width, height })
    const light = under.getContext('2d')
    light.drawImage(this.mask, 0, 0, width, height)

    brush.globalAlpha = 0.6
    brush.fillStyle = colour
    brush.fillRect(0, 0, width, height)
    brush.globalAlpha = 1
    brush.globalCompositeOperation = 'destination-out'
    brush.drawImage(under, 0, 0)
    if (this.any && lead === PENCIL) {
      const rim = Math.max(width, height) / 90
      brush.globalCompositeOperation = 'destination-over'
      brush.shadowColor = '#FFFFFF'
      brush.shadowBlur = rim * 2
      // Only the shadow is wanted. The shape that throws it is drawn outside the canvas.
      brush.shadowOffsetX = width * 2
      brush.globalCompositeOperation = 'source-over'
      for (let time = 0; time < 2; time++) brush.drawImage(under, -width * 2, 0)
      brush.shadowColor = 'transparent'
      brush.shadowOffsetX = 0
      brush.globalCompositeOperation = 'destination-out'
      brush.globalAlpha = 0.93
      brush.drawImage(under, 0, 0)
      brush.globalAlpha = 1
    }
    brush.globalCompositeOperation = 'source-over'
    this.#pencil(brush, width, height, lead, thick)
  }

  #light = null

  #pencil(brush, width, height, colour, thick) {
    const layer = this.#lead ??= document.createElement('canvas')
    Object.assign(layer, { width, height })
    const lead = layer.getContext('2d')
    for (const stroke of this.strokes) {
      lead.globalCompositeOperation = stroke.tool === 'eraser' ? 'destination-out' : 'source-over'
      lead.strokeStyle = lead.fillStyle = colour
      if (stroke.tool === 'box') {
        lead.lineWidth = Math.max(width, height) * 0.004
        lead.strokeRect(stroke.left * width, stroke.top * height, (stroke.right - stroke.left) * width, (stroke.bottom - stroke.top) * height)
      } else line(lead, stroke.points, width, height, stroke.tool === 'eraser' ? 0.045 : thick)
    }
    brush.drawImage(layer, 0, 0)
  }

  #lead = null

  drawing() {
    return this.mask.toDataURL('image/png')
  }
}

/** A stroke that comes back to where it began marks what lies inside. Any other marks what it covers. */
export function goesRound(points, shape) {
  if (points.length < 8) return false
  const seen = points.map(({ x, y }) => ({ x: x * shape, y }))
  const across = seen.map(point => point.x), down = seen.map(point => point.y)
  const [wide, high] = [across, down].map(side => Math.max(...side) - Math.min(...side))
  const nearest = Math.min(...seen.slice(-Math.ceil(seen.length / 3)).map(point => Math.min(...seen.slice(0, Math.ceil(seen.length / 3)).map(first => Math.hypot(point.x - first.x, point.y - first.y)))))
  let inside = 0
  seen.forEach((point, place) => { const next = seen[(place + 1) % seen.length]; inside += point.x * next.y - next.x * point.y })
  return nearest < Math.hypot(wide, high) * 0.3 && Math.abs(inside / 2) > wide * high * 0.35
}

function outline(points, width, height) {
  const path = new Path2D()
  points.forEach(({ x, y }) => path.lineTo(x * width, y * height))
  path.closePath()
  return path
}

function line(brush, points, width, height, share) {
  const size = Math.max(width, height) * share
  brush.lineCap = brush.lineJoin = 'round'
  if (points.length === 1) {
    brush.beginPath()
    brush.arc(points[0].x * width, points[0].y * height, size * (0.35 + points[0].press * 1.3) / 2, 0, Math.PI * 2)
    brush.fill()
  }
  for (let place = 1; place < points.length; place++) {
    const [from, to] = [points[place - 1], points[place]]
    brush.lineWidth = size * (0.35 + (from.press + to.press) * 0.65)
    brush.beginPath()
    brush.moveTo(from.x * width, from.y * height)
    brush.lineTo(to.x * width, to.y * height)
    brush.stroke()
  }
}
