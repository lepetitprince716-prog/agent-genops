/** The paper around a picture, in the picture's own pixels, as `beyond/papers.py` reads it. */
export const SIDES = ['left', 'top', 'right', 'bottom']
export const none = () => ({ left: 0, top: 0, right: 0, bottom: 0 })
export const isAny = paper => SIDES.some(side => paper[side] > 0)
export const sizeWith = ({ left, top, right, bottom }, [width, height]) => [left + width + right, top + height + bottom]

/** Every shape as [name, wide over high]. One that lies or stands as the picture does is there both ways. */
export const ratios = shapes => shapes.flatMap(({ id, ratio, either }) => either ? [[id, ratio], [id, 1 / ratio]] : [[id, ratio]])

/** The least new paper that gives this shape. `at` says where the picture lies in it, 0 left or top, 1 right or bottom. */
export function shaped(ratio, size, at = [.5, .5]) {
  const more = [Math.max(Math.round(size[1] * ratio) - size[0], 0), Math.max(Math.round(size[0] / ratio) - size[1], 0)]
  const [left, top] = more.map((side, way) => Math.round(side * at[way]))
  return { left, top, right: more[0] - left, bottom: more[1] - top }
}

/**
 * What a pull makes of the paper, and the shape it holds on to when it comes within `near` pixels of one.
 * `grip` is where one pulls: -1, 0 or 1 across and down. `all` steps back on every side at once.
 */
export function pulled(began, size, grip, [x, y], { all = false, near = 0, known = [] } = {}) {
  const paper = { ...began }
  if (all) {
    const share = Math.max(grip[0] * x / size[0], grip[1] * y / size[1])
    for (const [way, side] of [['left', 0], ['right', 0], ['top', 1], ['bottom', 1]]) paper[way] = Math.max(0, Math.round(began[way] + share * size[side]))
    return { paper, shape: '' }
  }
  const across = grip[0] < 0 ? 'left' : grip[0] > 0 ? 'right' : '', down = grip[1] < 0 ? 'top' : grip[1] > 0 ? 'bottom' : ''
  if (across) paper[across] = Math.max(0, Math.round(began[across] + grip[0] * x))
  if (down) paper[down] = Math.max(0, Math.round(began[down] + grip[1] * y))
  const [wide, high] = sizeWith(paper, size), found = []
  for (const [id, ratio] of known) {
    if (across) found.push([id, across, Math.round(high * ratio) - wide])
    if (down) found.push([id, down, Math.round(wide / ratio) - high])
  }
  const [id, side, off] = found.filter(([, side, off]) => Math.abs(off) <= near && paper[side] + off >= 0).sort((one, other) => Math.abs(one[2]) - Math.abs(other[2]))[0] ?? []
  if (!id) return { paper, shape: '' }
  paper[side] += off
  return { paper, shape: id }
}

/** The picture is moved on paper that stays as large as it is. */
export function moved(began, x, y) {
  const across = Math.round(Math.min(began.right, Math.max(-began.left, x))), down = Math.round(Math.min(began.bottom, Math.max(-began.top, y)))
  return { left: began.left + across, top: began.top + down, right: began.right - across, bottom: began.bottom - down }
}

/** The shape this paper has. */
export const shapeOf = ([width, height], known) => known.find(([, ratio]) => Math.abs(width - height * ratio) <= 1.5 || Math.abs(height - width / ratio) <= 1.5)?.[0] ?? ''
