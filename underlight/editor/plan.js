/** Where the sheets lie, from what each needs and the room there is. Only numbers: no page, no ComfyUI.
 *  A sheet is `{ id, kind, column, wide }` and, a picture (`gives`, `given`): `ratio`, `chrome` (height that is not picture), `inset` (width that is not),
 *  anything else: `least(wide)`, `wants(wide)`, and `open` when its field may take all the height there is.
 *  Boxes are `[left, top, wide, high]` with the head, from 0. */
export const HEAD = 52

const GUTTER = 56, BELOW = 48, REACH = 100, STACK = 24, CLOSE = 20, WRITES = 560
const SCALES = [1, 0.95, 0.9, 0.85, 0.8]
/** Narrower than this nobody writes under a picture. */
const NARROW = 440
const SMALLEST = { gives: 230, given: 110 }, NARROWEST = 210, GIVEN_IN_PANE = 200
/** How strict: a picture as large as one wants to see it, still to be recognised, or whatever comes of it and over the edge if need be. */
const GOOD = 1, SMALL = 0.45, ANY = 0

const isPicture = ({ kind }) => kind === 'gives' || kind === 'given'
const tall = (sheet, wide) => sheet.chrome + (wide - sheet.inset) / sheet.ratio
const wideFor = (sheet, high) => (high - sheet.chrome) * sheet.ratio + sheet.inset
const sum = numbers => numbers.reduce((all, each) => all + each, 0)

/** One picture in a box of this size at most, or null when it would be too small to see anything. */
function picture(sheet, wide, high, strict) {
  const its = Math.min(wide, wideFor(sheet, high))
  if (Math.min(its - sheet.inset, tall(sheet, its) - sheet.chrome) < SMALLEST[sheet.kind] * strict) return null
  const width = Math.max(its, NARROWEST)
  return [width, Math.max(Math.min(tall(sheet, width), high), sheet.chrome + 40)]
}

/** Share what is left among the sheets with words, none more than it wants. */
function fill(sheets, wide, left) {
  const high = new Map(sheets.map(sheet => [sheet, sheet.least(wide)]))
  let rest = left - sum(high.values())
  for (let hungry = sheets; rest > 1 && hungry.length;) {
    const share = rest / hungry.length
    for (const sheet of hungry) {
      const more = Math.min(share, sheet.wants(wide) - high.get(sheet))
      high.set(sheet, high.get(sheet) + more)
      rest -= more
    }
    hungry = hungry.filter(sheet => sheet.wants(wide) - high.get(sheet) > 1)
  }
  return high
}

function column(sheets, wide, room, gap, strict) {
  const words = sheets.filter(sheet => !isPicture(sheet)), pictures = sheets.filter(isPicture)
  const free = room - gap * (sheets.length - 1) - sum(words.map(sheet => sheet.least(wide)))
  if (free < 0 && strict) return null
  const sizes = new Map()
  let left = Math.max(free, strict ? 0 : sum(pictures.map(sheet => sheet.chrome + SMALLEST[sheet.kind]))), waiting = pictures.length
  for (const sheet of [...pictures].sort((one, other) => tall(one, wide) - tall(other, wide))) {
    const size = picture(sheet, wide, left / waiting--, strict)
    if (!size) return null
    sizes.set(sheet, size)
    left -= size[1]
  }
  const high = fill(words, wide, left + sum(words.map(sheet => sheet.least(wide))))
  for (const sheet of words) sizes.set(sheet, [wide, high.get(sheet)])
  return sizes
}

function row(sheets, wide, high, writes, strict) {
  const columns = [...new Set(sheets.map(sheet => sheet.column))].sort((one, other) => one - other).map(at => sheets.filter(sheet => sheet.column === at))
  const flexible = columns.filter(each => each.some(({ kind }) => kind === 'gives'))
  const fixed = each => Math.max(...each.map(sheet => (sheet.kind === 'writes' ? Math.max(sheet.wide, writes) : sheet.wide)))
  const rest = wide - GUTTER * (columns.length - 1) - sum(columns.filter(each => !flexible.includes(each)).map(fixed))
  const share = Math.max(rest / Math.max(flexible.length, 1), strict ? 0 : 400)
  if (rest < 0 && strict) return null
  const boxes = new Map()
  let left = 0
  for (const each of columns) {
    const sizes = column(each, flexible.includes(each) ? share : fixed(each), high, STACK, strict)
    if (!sizes) return null
    let top = 0
    for (const sheet of each) {
      const [itsWide, itsHigh] = sizes.get(sheet)
      boxes.set(sheet, [left, top, itsWide, itsHigh])
      top += itsHigh + STACK
    }
    left += Math.max(...[...sizes.values()].map(([itsWide]) => itsWide)) + GUTTER
  }
  for (const sheet of sheets) {
    const alone = columns.find(each => each.includes(sheet)).length === 1, beside = [...boxes].filter(([other]) => other.kind === 'gives').map(([, box]) => box[3])
    // The arrow from the lowest sheet before it comes in straight.
    const before = columns[columns.findIndex(each => each.includes(sheet)) - 1]
    if (!isPicture(sheet) && alone && before) boxes.get(sheet)[3] = Math.max(boxes.get(sheet)[3], ...before.map(each => boxes.get(each)[1] + Math.min(REACH, boxes.get(each)[3] / 2)))
    if (sheet.open && alone && beside.length) boxes.get(sheet)[3] = Math.max(boxes.get(sheet)[3], ...beside)
  }
  return boxes
}

/** What goes in above what one writes, and the picture at their right with all the room that is left. */
const OVER = 40, MEET = 60
function above({ gives, given, words: [writes, ...more] }, wide, high) {
  if (gives.length !== 1 || !given.length || !writes || more.length) return null
  const rest = wide - WRITES - GUTTER, right = rest > 0 && picture(gives[0], rest, high, GOOD), least = writes.least(WRITES), share = (WRITES - CLOSE * (given.length - 1)) / given.length
  if (!right || share < NARROWEST) return null
  const room = high - OVER - Math.max(least, Math.min(writes.wants(WRITES), high * .6)), sizes = given.map(sheet => picture(sheet, share, room, SMALL))
  if (sizes.includes(null)) return null
  const under = Math.max(...sizes.map(([, its]) => its)) + OVER, boxes = new Map([[gives[0], [WRITES + GUTTER, 0, ...right]], [writes, [0, under, WRITES, Math.min(high - under, Math.max(least, writes.wants(WRITES)))]]])
  if (right[1] < under + MEET) return null
  sizes.reduce((left, size, index) => (boxes.set(given[index], [left, under - OVER - size[1], ...size]), left + size[0] + CLOSE), 0)
  return boxes
}

function givenRow(sheets, wide, high, strict) {
  const share = (wide - CLOSE * (sheets.length - 1)) / sheets.length
  if (share < NARROWEST) return null
  return sheets.map(sheet => picture(sheet, share, Math.min(high, sheet.chrome + GIVEN_IN_PANE * Math.max(strict, SMALL)), ANY))
}

/** Two columns beside a chat only where the picture gains this much by it. */
const GAIN = 1.25, INSIDE = 260
const stacked = sheets => CLOSE * Math.max(sheets.length - 1, 0)

/** Beside a chat, all under each other: the picture, what one turns, what goes in. */
function under({ gives, given, words }, wide, high, strict) {
  const row = given.length ? givenRow(given, wide, high, strict) : []
  if (!row) return null
  const last = row.length ? Math.max(...row.map(([, its]) => its)) + CLOSE : 0
  const above = gives.length && words.length ? CLOSE : 0, boxes = new Map()
  // Both have the same edges, unless the picture is too narrow to write that way. What is written needs more height there, which leaves the picture less.
  let same = wide, pictures
  for (let tries = 0; tries < 12; tries++) {
    const need = sum(words.map(sheet => sheet.least(same))) + stacked(words)
    if (need + above + last > high && strict) return null
    pictures = gives.length ? column(gives, wide, Math.max(high - need - above - last, 0), CLOSE, strict) : new Map()
    if (!pictures) return null
    const edge = Math.max(0, ...[...pictures.values()].map(([its]) => its)), next = !given.length && edge >= NARROW ? Math.min(edge, same) : wide
    if (next === same) break
    same = next
  }
  let top = 0
  for (const [sheet, [its, itsHigh]] of pictures) {
    boxes.set(sheet, [(wide - its) / 2, top, its, itsHigh])
    top += itsHigh + CLOSE
  }
  const heights = fill(words, same, high - top - last - stacked(words))
  for (const sheet of words) {
    boxes.set(sheet, [(wide - same) / 2, top, same, heights.get(sheet)])
    top += heights.get(sheet) + CLOSE
  }
  row.reduce((left, size, index) => (boxes.set(given[index], [left, top, ...size]), left + size[0] + CLOSE), 0)
  return boxes
}

/** Beside a chat in two columns: what one turns, and the picture at its right. What goes in lies under either, where there is more room. */
function besides({ gives, given, words }, wide, high, left, strict) {
  const right = wide - left - CLOSE, pictures = column(gives, right, high, CLOSE, strict)
  if (!pictures) return null
  const boxes = new Map(), sides = [{ at: 0, wide: left, top: 0, used: sum(words.map(sheet => sheet.least(left))) + stacked(words) }, { at: left + CLOSE, wide: right, top: 0, used: sum([...pictures.values()].map(([, its]) => its)) + stacked(gives) }]
  if (sides[0].used > high && strict) return null
  const below = [[], []], base = Math.max(sides[0].used, sides[1].used), pair = given.length === 2 && high - base - CLOSE
  // Two that go in are a pair: on one line and equally high, one under each side.
  const together = pair > 0 && Math.min(pair, ...given.map((sheet, index) => tall(sheet, sides[index].wide)))
  const paired = together && given.every((sheet, index) => picture(sheet, sides[index].wide, together, strict))
  if (paired) for (const side of sides) side.used = base
  for (const [at, sheet] of given.entries()) {
    const index = paired ? at : sides[0].used <= sides[1].used ? 0 : 1, side = sides[index]
    const size = picture(sheet, side.wide, paired ? together : high - side.used - CLOSE, strict)
    if (!size) return null
    below[index].push([sheet, size])
    side.used += CLOSE + size[1]
  }
  const heights = fill(words, left, high - sum(below[0].map(([, [, its]]) => its + CLOSE)) - stacked(words))
  const lay = (side, sheet, [its, itsHigh]) => {
    boxes.set(sheet, [side.at, side.top, its, itsHigh])
    side.top += itsHigh + CLOSE
  }
  for (const sheet of words) lay(sides[0], sheet, [left, heights.get(sheet)])
  for (const [sheet, size] of pictures) lay(sides[1], sheet, size)
  if (paired) for (const side of sides) side.top = Math.max(sides[0].top, sides[1].top, base + CLOSE)
  below.forEach((some, index) => some.forEach(([sheet, size]) => lay(sides[index], sheet, size)))
  if (words.length === 1 && words[0].open && !below[0].length) boxes.get(words[0])[3] = Math.max(boxes.get(words[0])[3], ...[...pictures.values()].map(([, its]) => its))
  return boxes
}

/** Inside a sheet in a wide window: a title is not cut while there is room to spare. `tight` says by how much each sheet is too narrow. The sheets above and
 *  below it grow with it, those at its right move on. The one the picture leaves by, `[id, least]`, gives of its own room where there is no other. */
export function loosen(boxes, tight, room, [gives, least] = []) {
  const box = boxes.get(gives), lent = box && [...boxes.values()].every(each => each === box || each[0] + each[2] <= box[0]) ? Math.max(box[2] - least, 0) : 0
  let spare = Math.max(room, 0) + lent
  const its = new Map([...boxes].map(([id, box]) => [id, [...box]]))
  for (const [id, [, , was]] of [...boxes].sort(([, a], [, b]) => a[0] - b[0])) {
    const [at, , wide] = its.get(id), more = Math.min(Math.ceil((tight.get(id) ?? 0) - (wide - was)), Math.floor(spare)), end = at + wide
    if (more <= 0) continue
    spare -= more
    for (const box of its.values()) {
      if (box[0] >= end) box[0] += more
      else if (box[0] + box[2] >= end) box[2] += more
    }
  }
  if (lent) its.get(gives)[2] -= Math.max(lent - spare, 0)
  return its
}

/** Inside a sheet in a wide window: the last one, by which the picture leaves, takes the room that is left at the right. `box` with the head, `chrome` its height without the picture. */
export function widen([left, top, wide, high], { ratio, chrome }, room) {
  const its = Math.floor(Math.min(room.wide - left, (room.high - top - chrome) * ratio))
  return its > wide ? [left, top, its, Math.round(chrome + its / ratio)] : [left, top, wide, high]
}

const seen = (boxes, scale) => Math.max(0, ...[...boxes].filter(([{ kind }]) => kind === 'gives').map(([sheet, [, , wide, high]]) => (wide - sheet.inset) * (high - sheet.chrome) * scale * scale))

/** What one writes comes before places that may stay empty. */
const sorted = sheets => ({ gives: sheets.filter(({ kind }) => kind === 'gives'), given: sheets.filter(({ kind }) => kind === 'given'), words: sheets.filter(sheet => !isPicture(sheet)).sort((one, other) => (other.kind === 'writes') - (one.kind === 'writes')) })

function narrow(sheets, wide, high, strict) {
  const by = sorted(sheets)
  const one = under(by, wide, high, strict), two = wide >= 600 && by.gives.length && by.words.length ? [340, 380, 420].map(left => besides(by, wide, high, left, strict)).filter(Boolean) : []
  return [...(one ? [[one, GAIN]] : []), ...two.map(each => [each, 1])].sort(([a, by], [b, its]) => seen(b, 1) * its - seen(a, 1) * by)[0]?.[0]
}

/** The least height at which these fit into so many columns, one after the other from the top. */
function shelve(sheets, columns, wide, high) {
  const heights = sheets.map(sheet => sheet.least(Math.min(wide, WRITES)))
  const fill = room => {
    const at = []
    let index = 0, top = 0
    for (const its of heights) {
      if (top && top + its > room) [index, top] = [index + 1, 0]
      at.push([index, top, its])
      top += its + CLOSE
    }
    return index < columns ? at : null
  }
  if (Math.max(...heights) > high || !fill(high)) return null
  let [low, up] = [Math.max(...heights), high]
  while (up - low > 1) {
    const middle = (low + up) / 2
    if (fill(middle)) up = middle
    else low = middle
  }
  return new Map(fill(up).map(([index, top, its], each) => [sheets[each].id, [index * (Math.min(wide, WRITES) + CLOSE), top, Math.min(wide, WRITES), its].map(Math.round)]))
}

/** Each after all it gets something from, and otherwise as they came. `pairs` say what goes from which to which. */
export function inOrder(ids, pairs) {
  const left = [...ids], ready = id => !pairs.some(([from, to]) => to === id && from !== id && left.includes(from))
  return ids.map(() => left.splice(Math.max(left.findIndex(ready), 0), 1)[0])
}

/** Beside a chat, inside a sheet: its parts in their order, down and then in the next column. Null when one cannot see them all at 80 %. */
export function shelves(sheets, { wide, high }) {
  for (const scale of SCALES) {
    for (const columns of [1, 2, 3]) {
      const each = (wide / scale - CLOSE * (columns - 1)) / columns, boxes = each >= INSIDE && shelve(sheets, columns, each, high / scale)
      if (boxes) return { scale, boxes }
    }
  }
  return null
}

/** Inside a sheet in a wide window: the parts stand where the file has them, each as high as what is on it, and the ones below move up.
 *  `boxes` with the head, `needs` the height by number. */
export function hang(boxes, needs) {
  const laid = new Map(), beside = (one, other) => one[0] < other[0] + other[2] && other[0] < one[0] + one[2]
  for (const [id, box] of [...boxes].sort(([, one], [, other]) => one[1] - other[1])) {
    const above = [...laid].filter(([other]) => beside(box, boxes.get(other)) && boxes.get(other)[1] + boxes.get(other)[3] <= box[1] + 1)
    const top = above.length ? Math.max(...above.map(([other, its]) => its[1] + its[3] + Math.min(box[1] - boxes.get(other)[1] - boxes.get(other)[3], BELOW))) : box[1]
    laid.set(id, [box[0], top, box[2], needs.get(id)].map(Math.round))
  }
  return laid
}

/** `{ scale, boxes: Map(id -> box) }`: at full size when it fits, and never smaller than 80 %. */
export function plan(sheets, { wide, high }, beside) {
  const inRow = (scale, strict) => row(sheets, wide / scale, high / scale, WRITES, strict) ?? row(sheets, wide / scale, high / scale, 0, strict)
  const at = (scale, strict) => {
    if (beside) return narrow(sheets, wide / scale, high / scale, strict)
    const one = inRow(scale, strict), two = above(sorted(sheets), wide / scale, high / scale)
    return two && (!one || seen(two, 1) > seen(one, 1) * GAIN) ? two : one
  }
  const least = SCALES.at(-1), scale = SCALES.find(each => at(each, GOOD)) ?? least
  const boxes = at(scale, GOOD) ?? at(least, SMALL) ?? at(least, ANY) ?? row(sheets, wide / least, high / least, 0, ANY)
  return { scale, boxes: new Map([...boxes].map(([{ id }, box]) => [id, box.map(Math.round)])) }
}

/** What of ComfyUI's own rows and buttons stays away from a sheet that only does its part. An empty one waits for a picture and shows not even its field. */
export const bare = (id, isEmpty) => ` :root[data-underlight-sheet] .lg-node[data-node-id="${id}"] :is([data-testid=advanced-inputs-button], [data-testid=subgraph-enter-button]${isEmpty ? ', [data-testid=node-widget]' : ''}) { display: none; }`
