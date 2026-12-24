import { ROLES, broken, dressed, halves, isTall, pieces, scriptOf } from './words.js'
import { HERE, capOf, isPlain, measure, plainOf, stackOf, writes } from './type.js'
import { Ground, alike, framing, papers as coloured } from './ground.js'

/**
 * A composition is plain data, in thousandths of the picture's width:
 * `{ look, voice, script, canvas: [w, h], at: [x, y], tall, paper, blocks: [{ role, words, voice, way, align, loud, ink, rows: [{ text, size, x, y }] }] }`.
 * `x`, `y` are where the pen starts on the baseline, or the middle and the top of a column.
 */
const W = 1000
const FACTS = ['line', 'when', 'where', 'by']
const LOOKS = { open: ['book', 'loud', 'cut', 'tin', 'round', 'quiet', 'tale'], wall: ['loud', 'cut', 'round', 'tale', 'tin'], tower: ['tin', 'book', 'loud', 'tale', 'quiet', 'cut'], apart: ['quiet', 'book', 'tin', 'cut', 'round'], sheet: ['loud', 'book', 'round', 'cut', 'tale', 'tin', 'quiet'], behind: ['loud', 'round', 'tale', 'cut'], gallery: ['book', 'quiet', 'tin'], spine: ['loud', 'cut', 'tin', 'round', 'tale'] }
/** Looks that need paper beside the picture. */
const PAPERED = ['sheet', 'gallery', 'spine']
const looks = Object.keys(LOOKS)
/** Looks in which a title in Latin letters comes apart. They are made when somebody asks for one. */
const APART = ['tower', 'apart']
/** Looks that stand in the picture itself. In Latin letters they are the best there is on a clear sky, and else nothing beside those on paper. */
const ON_PICTURE = ['open', 'wall']
/** Looks that not every script or every shape of picture can have. Another one comes where they are asked for and cannot stand. */
const PARTIAL = ['gallery', 'spine']

const groundOf = ({ scene, script }, more) => new Ground(scene, { latin: script === 'latin', ...more })

const range = (count, make) => Array.from({ length: count }, (_, n) => make(n))
const cross = lists => Object.entries(lists).reduce((all, [key, values]) => all.flatMap(item => values.map(value => ({ ...item, [key]: value }))), [{}])

/** Where a look that is asked for cannot stand, another one comes. */
export function compose(given) {
  const found = ranked(given)
  return (found.length || !PARTIAL.includes(given.look) ? found : ranked({ ...given, look: '' })).map(({ cost, ...composition }) => composition)
}

/** With `sheet`, a width and a height, the words stand on paper that fills it below the picture or to its right. `bare` keeps it to the picture. `like` is a look that is rather kept, `paper` the colour of a paper that somebody has chosen. */
export function ranked({ scene, words, voices, language = '', look = '', voice = '', count = 3, sheet = null, bare = false, like = '', paper = '' }) {
  if (!words.title) return []
  const said = Object.values(words).join(''), script = scriptOf(said, language)
  const speaks = name => writes(name, script, said)
  const all = (voice ? [voice] : Object.keys(voices)).filter(name => voices[name].mood || voice).filter(name => voice || speaks(name))
  const wanted = all.length > 1 ? all.filter(name => name !== HERE) : all
  const page = { scene, words, script, voices, sheet, paper, u: Math.sqrt(W * scene.tall) / 100 }
  const found = [], free = looks.filter(name => !(bare && PAPERED.includes(name))), whole = script === 'latin' ? free.filter(name => !APART.includes(name)) : free
  const tried = sheet ? [['sheet']] : look ? [[look]] : [whole, free.filter(name => !whole.includes(name))]
  for (const names of tried) for (const name of found.length ? [] : names) {
    if (name === 'behind' && !scene.grid.cutout) continue
    const fit = LOOKS[name].filter(one => wanted.includes(one))
    const ranked = (fit.length ? fit : wanted).map((one, place) => ({ one, cost: unlike(voices[one].mood, scene.mood) + place * 0.12 })).sort((a, b) => a.cost - b.cost)
    for (const { one, cost } of ranked.slice(0, look ? 6 : 4)) {
      for (const best of made(name, { ...page, voice: one, weight: voices[one].weight })) found.push({ ...best, cost: best.cost + cost * 1.6 - (name === like ? 1 : 0) })
    }
  }
  return chosen(found, count, Boolean(look), Boolean(voice), script === 'latin').map(({ form, ...one }) => one)
}

const unlike = (mood, picture) => mood ? 0.35 * Math.abs(mood.graphic - picture.graphic) + 0.3 * Math.abs(mood.dark - picture.dark) + 0.5 * Math.abs(mood.colour - picture.colour) + 0.6 * Math.max(0, picture.busy - mood.busy) : 0

/** Voices that look like one another from afar. */
const HEAVY = ['loud', 'cut', 'round']

/** The best first. Every further one should look and speak differently, unless what is different is much worse. */
function chosen(found, count, oneLook, oneVoice, latin) {
  const picked = []
  while (picked.length < count && found.length) {
    const worth = one => one.cost + picked.reduce((sum, other) => sum + (!oneLook && other.look === one.look ? (other.form === one.form ? latin ? 5 : 2 : latin ? 1.8 : 1) + (other.paper === one.paper ? 0.4 : 0) : 0) + (!oneLook && latin && alike(other.paper, one.paper) ? 2 : 0) + (!oneVoice && other.voice === one.voice ? latin ? 2.2 : 1.5 : !oneVoice && latin && HEAVY.includes(other.voice) && HEAVY.includes(one.voice) ? 0.6 : 0), 0)
    picked.push(found.splice(found.reduce((best, one, place) => (worth(one) < worth(found[best]) ? place : best), 0), 1)[0])
  }
  return picked
}

/** How pale the letters come out is only known with their ink, which takes longer to find, so only the best few are asked. */
const TRIED = 8

function made(look, page) {
  const ways = {}
  for (const option of BUILDERS[look](page)) (ways[`${option.ground.paper} ${option.form}`] ??= []).push({ ...option, cost: option.cost + option.ground.judge(option.blocks, page.weight) })
  return Object.values(ways).map(options => options.sort((a, b) => a.cost - b.cost).slice(0, TRIED).map(option => finished(look, page, option)).reduce((best, one) => one.cost < best.cost ? one : best))
}

function finished(look, page, { ground, blocks, cost, form }) {
  ground.ink(blocks)
  return {
    cost: cost + ground.pale(blocks) + (page.script === 'latin' ? unruly(look, ground, blocks) : 0), form, look, voice: page.voice, script: page.script, canvas: ground.canvas, at: ground.at, tall: page.scene.tall, paper: ground.paper,
    blocks: blocks.map(({ boxes, ...block }) => block)
  }
}

/** What a poster in Latin letters loses beyond its place: black and white beside each other, and over a picture a title that is small or hardly larger than the date, or ground that is not calm. */
function unruly(look, ground, blocks) {
  const both = [ground.scene.inks.light, ground.scene.inks.dark].every(ink => blocks.some(block => block.ink === ink)) ? 2 : 0
  if (!ON_PICTURE.includes(look)) return both
  const title = blocks.find(block => block.role === 'title'), largest = block => Math.max(...block.rows.map(row => row.size))
  const rank = largest(title) / Math.max(1, ...blocks.filter(block => block !== title).map(largest))
  // two calm halves, night and snow, are no calm ground for a line that crosses them
  const calm = ground.unrest(title.boxes) < 0.02 && ground.contrast(title.ink, title.boxes, 0.02) >= 3
  const small = Math.max(0, Math.log2(0.1 * Math.sqrt(W * ground.scene.tall) / largest(title)))
  return both + 3 * Math.max(0, 1.7 - rank) + 3 * small + (calm ? -1 : 4)
}

const inked = line => line.long - line.before - line.after

const titleParts = page => page.words.title.split('\n').map(line => pieces(dressed(line.trim(), page.script), page.script))

/** Letters that are open or pointed at the left stand a little over the edge, or it looks dented there. A quotation mark hangs outside. */
const OVER = { T: 0.03, V: 0.025, W: 0.02, Y: 0.035, A: 0.015, O: 0.01, C: 0.01, G: 0.01, Q: 0.01, f: 0.02, t: 0.015 }
const hung = (text, line, script) => ({ text, ...line, ...(script === 'latin' ? { before: line.hang[0] || line.before + (OVER[text[0]] ?? 0) } : {}) })

/** The title in so many lines, each with its measure. */
function titled(page, count, way = 'across') {
  const { voice, script, words } = page
  const stack = stackOf(voice, script)
  const loud = way === 'across' && ['hans', 'hant', 'ja'].includes(script) && page.weight > 0.6
  const paragraphs = titleParts(page)
  const width = text => measure(text, stack, way, loud).long
  const lines = paragraphs.length > 1 ? paragraphs.map(parts => parts.join('').trim()) : broken(paragraphs[0], count, width)
  const letters = lines.map(text => [...text].length)
  const lonely = paragraphs.length < 2 && !['latin', 'ko'].includes(script) && Math.min(...letters) === 1 && Math.max(...letters) > 1 ? 1.4 : script === 'latin' && lines.length > 1 && width(lines.at(-1)) < 0.4 * Math.max(...lines.map(width)) ? 0.9 : 0
  return { stack, loud, lines: lines.map(text => hung(text, measure(text, stack, way, loud), script)), words: words.title, cap: capOf(stack), lonely }
}

const counts = page => {
  const paragraphs = titleParts(page)
  return paragraphs.length > 1 ? [paragraphs.length] : range(Math.min(paragraphs[0].length, 5), n => n + 1)
}

/** Lines of one size, set close. Returns the block with the ink's own top left corner at 0, 0. */
function stacked(page, set, size, align, leading) {
  const wide = Math.max(...set.lines.map(inked)) * size
  const top = set.lines[0].up * size
  const rows = set.lines.map((line, n) => {
    const own = inked(line) * size
    const x = align === 'left' ? 0 : align === 'right' ? wide - own : (wide - own) / 2
    return { text: line.text, size, x: x - line.before * size, y: top + n * leading * size, box: [x, n * leading * size + top - line.up * size, own, (line.up + line.down) * size] }
  })
  const last = set.lines.at(-1)
  return { block: { role: 'title', words: set.words, voice: page.voice, way: 'across', align, loud: set.loud, rows }, wide, high: top + (set.lines.length - 1) * leading * size + last.down * size }
}

/** Every line as wide as the measure, so that short words shout. A sentence in Latin letters keeps one size, or it reads as two; its longest line is as wide as the measure. */
function justified(page, set, wide, most, gap) {
  if (page.script === 'latin') return stacked(page, set, Math.min(wide / Math.max(...set.lines.map(inked)), most), 'left', set.cap + 0.21)
  let y = 0
  const rows = set.lines.map(line => {
    const size = Math.min(wide / inked(line), most)
    y += line.up * size
    const row = { text: line.text, size, x: -line.before * size, y, box: [0, y - line.up * size, inked(line) * size, (line.up + line.down) * size] }
    y += line.down * size + gap
    return row
  })
  return { block: { role: 'title', words: set.words, voice: page.voice, way: 'across', align: 'left', loud: set.loud, rows }, wide, high: y - gap }
}

const moved = ({ block }, x, y) => ({ ...block, rows: block.rows.map(({ box, ...row }) => ({ ...row, x: row.x + x, y: row.y + y })), boxes: block.rows.map(({ box: [left, top, wide, high] }) => [left + x, top + y, left + x + wide, top + y + high]) })

/** Who says the date. Small capitals of a black letter are riddles, so there the plain voice does. */
const dated = page => page.script === 'latin' && page.voice === 'tale' ? 'plain' : page.voice

/** One of the small texts, broken where it has to be. */
function small(page, role, size, wide, align, strong) {
  const voice = strong ? dated(page) : page.weight < 0.45 ? page.voice : plainOf(page.voice)
  const stack = stackOf(voice, page.script)
  const width = text => measure(text, stack).long * size
  const latin = page.script === 'latin'
  const lines = page.words[role].split('\n').flatMap(line => {
    const said = dressed(line, page.script, role), parts = latin && role === 'when' ? halves(said) : pieces(said, page.script)
    let count = 1
    while (count < parts.length && Math.max(...broken(parts, count, width).map(width)) > wide) count++
    return broken(parts, count, width).map((part, n, all) => n < all.length - 1 ? part.replace(/[,，、]$/, '') : part)
  })
  const set = { stack, loud: false, words: page.words[role], lines: lines.map(text => { const { hang, ...line } = measure(text, stack); return { text, ...line, before: hang[0] || (latin ? line.before : 0), after: hang[1] } }) }
  const leading = page.script === 'latin' ? strong ? 1.02 : 1.24 : strong ? 1.12 : 1.45
  const built = stacked({ ...page, voice }, set, size, align, leading)
  built.block.role = role
  built.fits = Math.max(...set.lines.map(line => line.long * size)) <= wide * 1.02
  return built
}

/** The size at which every line a person wrote stays one line: a day is not torn from its hour. */
const inOneLine = (page, role, wide) => 0.99 * wide / Math.max(...page.words[role].split('\n').map(line => measure(line.trim(), stackOf(page.voice, page.script)).long))

/** The small texts under one another. The time is what people look for, so it may be large. */
function list(page, { wide, align, size, big = 0, roles = FACTS }) {
  if (page.script === 'latin') return credits(page, { wide, align, size: Math.max(size, 3.5 * page.u), roles })
  const items = []
  let y = 0, most = 0, fits = true
  for (const role of roles.filter(role => page.words[role])) {
    const strong = Boolean(big) && role === 'when'
    const item = small(page, role, strong ? size * Math.min(big, Math.max(1.15, inOneLine(page, role, wide) / size)) : size, wide, align, strong)
    if (items.length) y += strong || items.at(-1).strong ? size * 0.8 : size * 0.7
    items.push({ item, y, strong })
    y += item.high
    most = Math.max(most, item.wide)
    fits &&= item.fits
  }
  const at = (x, top) => items.map(({ item, y }) => moved(item, align === 'left' ? x : align === 'right' ? x - item.wide : x - item.wide / 2, top + y))
  return { at, wide: most, high: y, fits, empty: !items.length }
}

function room(page, share = 4.6) {
  const [left, top, right, bottom] = page.scene.frame
  const m = share * page.u * (right - left > 990 ? 1 : 0.8)
  return { left: left + m, top: top + m, right: right - m, bottom: bottom - m, wide: right - left - 2 * m, high: bottom - top - 2 * m, m }
}

const smallest = page => 3 * page.u
const shrunk = (size, wanted) => 1.5 * Math.max(0, Math.log2(wanted / size))

const BUILDERS = {
  /** In the emptiest part of the picture, as large as it allows. */
  open(page) {
    const ground = groundOf(page), area = room(page), found = [], wanted = 21 * page.u
    for (const count of counts(page)) {
      const set = titled(page, count)
      const longest = Math.max(...set.lines.map(line => line.long))
      const leading = page.script === 'latin' ? (set.cap + 0.2) * (page.weight > 0.6 ? 1 : 1.08) : 1.08
      const full = Math.min(area.wide / longest, area.high * 0.62 / (count * leading), 30 * page.u)
      for (const s of [1, 0.85, 0.72, 0.6, 0.5, 0.41]) {
        const size = full * s
        if (size < smallest(page) * 1.5) continue
        for (const align of ['left', 'right']) {
          const title = stacked(page, set, size, align, leading)
          const facts = list(page, { wide: Math.max(area.wide * 0.55, Math.min(title.wide, area.wide)), align, size: Math.max(smallest(page), Math.min(size * 0.2, 3.6 * page.u)), big: size > 9 * page.u ? 1.9 : 0 })
          const x = align === 'left' ? area.left : area.right - title.wide, edge = align === 'left' ? area.left : area.right
          const gap = Math.max(size * 0.24, 2.2 * page.u)
          const together = title.high + (facts.empty ? 0 : gap + facts.high)
          for (const step of range(9, n => n / 8)) {
            const top = area.top + (area.bottom - area.top - together) * step
            const cost = shrunk(size, wanted) + set.lonely + (step % 1 ? 0.22 : 0) + (align === 'right' ? 0.1 : 0) + (facts.fits ? 0 : 1)
            if (together <= area.high) found.push({ ground, cost, blocks: [moved(title, x, top), ...facts.at(edge, top + title.high + gap)] })
            if (facts.empty || step % 1 || title.high + facts.high + gap * 3 > area.high) continue
            const y = step ? area.bottom - title.high : area.top
            for (const other of page.script === 'latin' ? [edge] : [area.left, area.right]) {
              const far = list(page, { wide: area.wide * 0.6, align: other === area.left ? 'left' : 'right', size: Math.max(smallest(page), 3 * page.u), big: size > 9 * page.u ? 1.9 : 0 })
              found.push({ ground, cost: shrunk(size, wanted) + set.lonely + 0.12, blocks: [moved(title, x, y), ...far.at(other, step ? area.top : area.bottom - far.high)] })
            }
          }
        }
      }
    }
    return found
  },

  /** A wall of letters: every line fills the width. */
  wall(page) {
    const ground = groundOf(page), area = room(page, 4), found = []
    for (const count of counts(page).filter(count => count < 5)) {
      const set = titled(page, count)
      for (const s of [1, 0.8, 0.62]) {
        const title = justified(page, set, area.wide * s, 46 * page.u, page.script === 'latin' ? 1.5 * page.u : 0.6 * page.u)
        const least = Math.min(...title.block.rows.map(row => row.size)), most = Math.max(...title.block.rows.map(row => row.size))
        if (title.high > area.high * 0.7 || least < 6 * page.u) continue
        const [first, ...others] = columns(page, area)
        for (const step of range(7, n => n / 6)) for (const facts of [first, ...others]) for (const above of facts.high ? [false, true] : [false]) {
          const free = area.high - title.high - facts.high - 3 * page.u
          if (free < 0) continue
          const top = area.top + (above ? facts.high + 3 * page.u : 0) + free * step
          for (const x of s < 1 ? [area.left, area.right - title.wide] : [area.left])
            found.push({ ground, cost: shrunk(least, 13 * page.u) + set.lonely + (most > 2.6 * least ? 0.8 : 0) + (step % 1 ? 0.35 : 0) + (1 - s) * 0.8 + (above && page.script === 'latin' ? 1.5 : 0), blocks: [moved(title, x, top), ...facts.at(above ? area.top : area.bottom - facts.high)] })
        }
      }
    }
    return found
  },

  /** One tall line along the side; in columns for scripts that know them. */
  tower(page) {
    const ground = groundOf(page), area = room(page), found = [], upright = !['latin', 'ko'].includes(page.script)
    for (const count of counts(page).filter(count => count <= (upright ? 3 : 2))) {
      const set = titled(page, count, upright ? 'down' : 'across')
      const longest = Math.max(...set.lines.map(line => line.long))
      for (const s of [1, 0.84, 0.7, 0.56, 0.44]) for (const side of ['right', 'left']) {
        const size = Math.min(area.high / longest, (upright ? 24 : 30) * page.u) * s
        if (size < 6 * page.u) continue
        if (!upright) {
          const block = climbing(page, set, size, side, area)
          for (const other of ['bottom', 'top']) {
            const facts = list(page, { wide: area.wide - block.deep - 4 * page.u, align: side === 'left' ? 'right' : 'left', size: Math.max(smallest(page), 3 * page.u), big: 2 })
            const edge = side === 'left' ? area.right : area.left
            found.push({ ground, cost: shrunk(size, 16 * page.u) + (side === 'right' ? 0.15 : 0) + (facts.fits ? 0 : 1), blocks: [block.block, ...facts.at(edge, other === 'top' ? area.top : area.bottom - facts.high)] })
          }
          continue
        }
        for (const end of ['top', 'bottom']) found.push({ ground, cost: shrunk(size, 15 * page.u) + set.lonely + (side === 'left' ? 0.2 : 0) + (end === 'bottom' ? 0.2 : 0), blocks: hanging(page, set, size, side, end, area) })
      }
    }
    return found.filter(option => option.blocks.every(block => block.boxes.every(([left, top, right, bottom]) => left > area.left - 2 && right < area.right + 2 && top > area.top - 2 && bottom < area.bottom + 2)))
  },

  /** The words stand apart from each other, with the picture between them. */
  apart(page) {
    const ground = groundOf(page), area = room(page, 5), found = [], solid = !['latin', 'ko'].includes(page.script)
    const letters = [...page.words.title.replace(/\s/g, '')]
    const facts = (align, wide = 0.5) => list(page, { wide: area.wide * wide, align, size: Math.max(smallest(page), 2.9 * page.u), big: 1.8 })
    if (solid && letters.length > 1 && letters.length < 7 && letters.every(isTall) && !/[^\p{L}ー]/u.test(letters.join(''))) {
      const stack = stackOf(page.voice, page.script)
      for (const s of [1, 0.8, 0.62]) for (const way of ['across', 'down']) {
        const long = way === 'across' ? area.wide : area.high
        const size = Math.min(long / (letters.length * 1.28), 24 * page.u) * s
        if (size < 8 * page.u) continue
        const pitch = (long - size) / (letters.length - 1)
        const places = way === 'across' ? range(7, n => area.top + (area.high - size) * n / 6) : [area.left, area.right - size]
        for (const place of places) {
          const rows = letters.map((text, n) => ({ text, size, x: way === 'across' ? area.left + n * pitch : place, y: (way === 'across' ? place : area.top + n * pitch) + size * 0.86 }))
          const title = { role: 'title', words: page.words.title, voice: page.voice, way: 'across', align: 'left', apart: way, loud: false, rows, boxes: rows.map(row => [row.x, row.y - size * 0.84, row.x + size, row.y + size * 0.1]) }
          for (const align of ['left', 'right']) for (const end of ['top', 'bottom']) {
            const built = facts(align)
            const x = align === 'left' ? area.left + (way === 'down' && place === area.left ? size * 1.4 : 0) : area.right - (way === 'down' && place !== area.left ? size * 1.4 : 0)
            const y = end === 'top' ? area.top : area.bottom - built.high
            if (way === 'across' && (end === 'top' ? place < y + built.high + 2 * page.u : place + size > y - 2 * page.u)) continue
            found.push({ ground, cost: shrunk(size, 15 * page.u) + 0.15, blocks: [title, ...built.at(x, y)] })
          }
        }
      }
      return found
    }
    for (const count of counts(page).filter(count => count > 1)) {
      const set = titled(page, count), longest = Math.max(...set.lines.map(line => line.long))
      for (const s of [1, 0.8, 0.64]) for (const reach of [0.4, 0.62, 0.8]) for (const start of [0, 0.5, 1]) for (const first of [0, 1]) {
        const size = Math.min(area.wide / longest, 26 * page.u) * s
        const high = area.high * reach
        if (size < 7 * page.u || high < count * size * 1.15) continue
        const top = area.top + (area.high - high) * start
        const rows = set.lines.map((line, n) => {
          const own = inked(line) * size, y = top + (high - size * line.up) * n / (count - 1) + size * line.up, x = (n + first) % 2 ? area.right - own : area.left
          return { text: line.text, size, x: x - line.before * size, y, box: [x, y - line.up * size, x + own, y + line.down * size] }
        })
        const title = { role: 'title', words: page.words.title, voice: page.voice, way: 'across', align: 'left', apart: 'rows', loud: set.loud, rows: rows.map(({ box, ...row }) => row), boxes: rows.map(row => row.box) }
        for (const align of ['left', 'right']) for (const end of [0, 1]) {
          const built = facts(align, 0.45)
          const y = end ? area.bottom - built.high : area.top
          found.push({ ground, cost: shrunk(size, 15 * page.u) + 0.1, blocks: [title, ...built.at(align === 'left' ? area.left : area.right, y)] })
        }
      }
    }
    return found
  },

  /** The picture stays whole, and a strip of coloured paper beside it carries the words. */
  sheet(page) {
    if (page.script === 'latin') page = { ...page, u: Math.sqrt(page.sheet ? page.sheet[0] * page.sheet[1] : W * (page.scene.tall + 420)) / 100 }
    const { scene, u } = page, tight = page.script === 'latin' && page.sheet, m = (tight ? 4 : 5) * u, found = [], beside = page.sheet?.[0] > W, given = page.sheet && (beside ? page.sheet[1] : page.sheet[1] - scene.tall)
    const left = beside ? W + m : m, right = (beside ? page.sheet[0] : W) - m, from = beside ? 0 : scene.tall
    const papers = papersOf(page)
    for (const count of counts(page).filter(count => count < 4)) for (const s of given ? [1, 0.8, 0.62, 0.48] : [1]) {
      const set = titled(page, count), wide = (right - left) * s
      const title = page.weight > 0.6 ? justified(page, set, wide, 40 * u, 1.4 * u) : stacked(page, set, Math.min(wide / Math.max(...set.lines.map(line => line.long)), 26 * u), 'left', page.script === 'latin' ? set.cap + 0.24 : 1.12)
      const least = Math.min(...title.block.rows.map(row => row.size)), most = Math.max(...title.block.rows.map(row => row.size))
      const [across, under] = columns(page, { left, right, wide: right - left }), facts = beside && under || across
      const needed = title.high + (facts.high ? facts.high + 4 * u : 0) + 2 * m, tall = given || needed
      if (needed > tall || !given && tall > scene.tall * 1.05 || least < (tight ? 5 : 6) * u) continue
      papers.forEach((paper, place) => {
        const ground = groundOf(page, { paper, canvas: beside ? page.sheet : [W, from + tall] })
        found.push({ ground, cost: (page.script === 'latin' ? 2.4 : 1.9) + place * 0.12 + set.lonely + shrunk(least, 12 * u) + (most > 2.6 * least ? 0.6 : 0) + 0.8 * Math.max(0, tall / scene.tall - 0.5) + (tall - needed) / tall + (page.script === 'latin' && !given && from + tall > 1.75 * W ? 1.5 : 0) + (page.script === 'latin' && count > 2 ? 0.7 : 0), blocks: [moved(title, left, from + m), ...facts.at(from + tall - m - facts.high)] })
      })
    }
    if (tight) return [...found, ...(beside ? climbs : abreast)(page, papers, m)]
    return given ? found : [...found, ...corner(page, papers)]
  },

  /** The picture hangs in wide pale paper. A fine title stands under it, small and sure of itself, and everything begins at its left edge. */
  gallery(page) {
    if (page.script !== 'latin') return []
    const { scene } = page, found = [], tall = scene.tall
    const margin = 0.13 * Math.sqrt(W * Math.max(tall, W)), wide = W + 2 * margin, u = Math.sqrt(wide * (tall + 4 * margin)) / 100
    const words = { ...page, u }, paper = page.paper || framing(scene.inks)
    for (const count of counts(page).filter(count => count < 4)) {
      const set = titled(page, count), leading = set.cap + 0.34
      const size = Math.min(W / Math.max(...set.lines.map(line => line.long)), 9 * u)
      if (size < 6.4 * u) continue
      const title = stacked(page, set, size, 'left', leading), facts = credits(words, { wide: W, size: 4.4 * u, big: 1.2 })
      if (!facts.fits) continue
      const top = margin + tall + 0.62 * margin, foot = top + title.high + (facts.empty ? 0 : 4.2 * u), high = foot + facts.high + margin
      const ground = groundOf(page, { paper, canvas: [wide, high], at: [margin, margin] })
      found.push({ ground, cost: 1.5 + set.lonely + (page.weight > 0.45 ? 1 : 0) + shrunk(size, 9 * u) + 0.45 * (count - 1), blocks: [moved(title, margin, top), ...facts.at(margin, foot)] })
    }
    return found
  },

  /** A strip of coloured paper beside the picture over its full height. The title climbs on it, and what one needs to know stands at its foot. */
  spine(page) {
    if (page.script !== 'latin' || page.scene.tall < 0.95 * W) return []
    const { scene } = page, tall = scene.tall, u = Math.sqrt(1330 * tall) / 100, m = 4.6 * u, words = { ...page, u }, found = []
    for (const count of counts(page).filter(count => count < 3)) for (const s of [1, 0.88, 0.76]) for (const column of [24, 28, 33]) {
      const set = titled(page, count), facts = credits(words, { wide: column * u, size: 3.5 * u })
      if (!facts.fits) continue
      const area = { left: m, bottom: tall - m - (facts.empty ? 0 : facts.high + 5 * u) }
      const size = Math.min((area.bottom - m) / Math.max(...set.lines.map(line => line.long)), 28 * u) * s
      if (size < 11 * u) continue
      const title = climbing(page, set, size, 'left', area), strip = 2 * m + Math.max(title.deep, facts.wide)
      if (strip > 0.5 * W) continue
      papersOf(page).forEach((paper, place) => [0, 1].forEach(right => {
        const ground = groundOf(page, { paper, canvas: [W + strip, tall], at: [right ? 0 : strip, 0] }), x = right ? W : 0
        found.push({ ground, cost: 1.5 + set.lonely + place * 0.12 + right * 0.1 + 4 * (1 - s) + shrunk(size, 15 * u) + (facts.empty ? 0 : 1.2 * Math.abs(title.deep - facts.wide) / strip), blocks: [{ ...title.block, rows: title.block.rows.map(row => ({ ...row, x: row.x + x })), boxes: title.block.boxes.map(([left, top, right, bottom]) => [left + x, top, right + x, bottom]) }, ...facts.at(m + x, tall - m - facts.high)] })
      }))
    }
    return found
  },

  /** A large word that the figure stands in front of. */
  behind(page) {
    const found = BUILDERS.wall(page)
    const ground = groundOf(page, { behind: true })
    return found.map(option => ({ ...option, ground, cost: option.cost + 0.3, blocks: option.blocks.map(block => block.role === 'title' ? { ...block, behind: true, boxes: block.boxes.flatMap((box, n) => lettersOf(box, [...block.rows[n].text].length)) } : block) }))
  }
}

/** Paper beside the picture on a sheet of a given shape: the title climbs it where across it would be small, or find no room. */
function climbs(page, papers, m) {
  const { u } = page, [wide, tall] = page.sheet, room = wide - W - 2 * m, facts = credits(page, { wide: room, size: 3.7 * u })
  if (!facts.fits) return []
  const area = { left: W + m, bottom: tall - m - (facts.empty ? 0 : facts.high + 5 * u) }
  return counts(page).filter(count => count < 3).flatMap(count => {
    const set = titled(page, count), size = Math.min((area.bottom - m) / Math.max(...set.lines.map(line => line.long)), room / climbing(page, set, 1, 'left', area).deep, 34 * u)
    if (size < 6 * u) return []
    const title = climbing(page, set, size, 'left', area)
    return papers.map((paper, place) => ({
      ground: groundOf(page, { paper, canvas: page.sheet }), cost: 2.4 + place * 0.12 + set.lonely + shrunk(size, 12 * u) + 1.2 * (1 - title.deep / room), blocks: [title.block, ...facts.at(W + m, tall - m - facts.high)]
    }))
  })
}

/** Paper below the picture on a sheet of a given shape: where it is low, date and place stand to the right of the title and hang from the same line. */
function abreast(page, papers, m) {
  const { u, scene } = page, high = page.sheet[1] - scene.tall - 2 * m, whole = W - 2 * m, facts = credits(page, { wide: 0.36 * whole, size: 3.5 * u })
  if (high > 0.4 * W || facts.empty || !facts.fits || facts.high > high) return []
  return counts(page).filter(count => count < 3).flatMap(count => {
    const set = titled(page, count), leading = set.cap + 0.22, one = stacked(page, set, 1, 'left', leading), size = Math.min(0.58 * whole / one.wide, high / one.high, 34 * u)
    if (size < 6 * u) return []
    const title = stacked(page, set, size, 'left', leading), top = scene.tall + m
    return papers.map((paper, place) => ({
      ground: groundOf(page, { paper, canvas: page.sheet }), cost: 2.6 + place * 0.12 + set.lonely + shrunk(size, 12 * u) + 0.8 * (1 - Math.max(title.high, facts.high) / high),
      blocks: [moved(title, m, top), ...facts.at(m + 0.64 * whole, top)]
    }))
  })
}

/** Papers the words may stand on: the picture's own strongest colours, its dark and its light. */
const papersOf = ({ scene, paper, script }) => paper ? [paper] : script === 'latin' ? [...new Set([...coloured(scene.inks), scene.inks.dark, scene.inks.paper])] : [...scene.inks.own.filter(one => one.strength > 0.09).slice(0, 2).map(one => one.ink), scene.inks.dark, scene.inks.paper]

/** Date and place, what one has to know to come, larger than the rest. All of it begins at one edge, a line of it is one thing and only breaks after a comma. */
function credits(page, { wide, size, big = 1.45, align = 'left', roles = ['line', 'when', 'where', 'by'] }) {
  const items = []
  let y = 0, most = 0, fits = true
  for (const role of roles.filter(role => page.words[role])) {
    const strong = role === 'when', item = small(page, role, strong ? Math.max(size, Math.min(size * big, 0.99 * wide / widest(page, role))) : size, wide, align, strong)
    if (items.length) y += size * (items.at(-1).role === 'line' ? 1 : 0.62)
    items.push({ item, y, role })
    y += item.high
    most = Math.max(most, item.wide)
    fits &&= item.fits
  }
  return { at: (x, top) => items.map(({ item, y }) => moved(item, align === 'left' ? x : x - item.wide, top + y)), wide: most, high: y, fits, empty: !items.length }
}

/** How wide the date comes at size 1 when it breaks where it may. */
const widest = (page, role) => Math.max(...page.words[role].split('\n').flatMap(line => halves(dressed(line, page.script, role))).map(text => measure(text.trim(), stackOf(dated(page), page.script)).long))

/** The title across the whole top of the paper, the small texts down its left side, and the picture running out to the lower right. */
function corner(page, papers) {
  const { scene, script } = page, upright = !['latin', 'ko'].includes(script), side = script !== 'latin' ? 330 : FACTS.some(role => page.words[role]) ? 470 : 250, wide = W + side, u = Math.sqrt(wide * (scene.tall + side)) / 100, m = 5 * u, found = []
  const words = { ...page, u }
  for (const count of counts(page).filter(count => count < 3)) {
    const set = titled(page, count), title = justified(page, set, wide - 2 * m, 34 * u, 1.6 * u)
    const sizes = title.block.rows.map(row => row.size), least = Math.min(...sizes), most = Math.max(...sizes), top = title.high + 1.9 * m
    if (least < 8 * u || top > scene.tall * 0.62) continue
    const space = side - 1.6 * m, size = (script === 'latin' ? 3.7 : 2.6) * u, date = upright && page.words.when ? upwards(words, size * 1.9, m, top) : null
    const together = script === 'latin', head = date ? null : list(words, { wide: space, align: 'left', size, big: 1.5, roles: together ? [] : ['when'] }), foot = list(words, { wide: space, align: 'left', size, roles: together ? ['line', 'when', 'where', 'by'] : FACTS.filter(role => role !== 'when') })
    if (!foot.fits || (date?.deep ?? head.high) + foot.high + m > scene.tall - m) continue
    papers.forEach((paper, place) => {
      const ground = groundOf(page, { paper, canvas: [wide, top + scene.tall], at: [side, top] })
      const facts = [...(date ? [date.block] : head.at(m, top)), ...foot.at(m, top + scene.tall - m - foot.high)]
      found.push({ ground, form: 'corner', cost: (scene.tall < W && script !== 'latin' ? 2.3 : 1.7) + place * 0.12 + set.lonely + shrunk(least, 15 * u) + (most > 2.2 * least ? 0.8 : 0) + (head && !head.fits ? 1 : 0), blocks: [moved(title, m, m), ...facts] })
    })
  }
  return found
}

/** A date in columns, the first one on the right. */
function upwards(page, size, x, y) {
  const stack = stackOf(page.voice, page.script), lines = page.words.when.split(/\n|\s+(?=[^)）]*$)/).map(text => text.trim()).filter(Boolean)
  const long = lines.map(text => measure(text, stack, 'down').long * size), pitch = size * 1.35
  const rows = lines.map((text, n) => ({ text, size, x: x + size / 2 + (lines.length - 1 - n) * pitch, y }))
  return { deep: Math.max(...long), block: { role: 'when', words: page.words.when, voice: page.voice, way: 'down', align: 'left', loud: false, rows, boxes: rows.map((row, n) => [row.x - size * 0.48, y, row.x + size * 0.48, y + long[n]]) } }
}

const lettersOf = ([left, top, right, bottom], count) => range(count, n => [left + (right - left) * n / count, top, left + (right - left) * (n + 1) / count, bottom])

/** The small texts side by side, first in up to three columns, else as one list. */
function columns(page, area) {
  const size = 3.3 * page.u, gap = 3 * page.u
  if (page.script === 'latin') {
    const all = credits(page, { wide: area.wide, size: 3.7 * page.u })
    return [{ high: all.high, at: top => all.at(area.left, top) }]
  }
  const roles = FACTS.filter(role => page.words[role])
  if (!roles.length) return [{ high: 0, at: () => [] }]
  const groups = [roles.filter(role => role === 'when'), roles.filter(role => role !== 'when')].filter(group => group.length)
  const built = groups.map(group => list(page, { wide: (area.wide - gap) * (groups.length > 1 ? group[0] === 'when' ? 0.5 : 0.5 : 0.8), align: 'left', size, big: 2.1, roles: group }))
  const high = Math.max(...built.map(one => one.high))
  const second = area.left + Math.max(built[0].wide + gap * 1.5, area.wide * 0.5)
  const beside = { high, at: top => built.flatMap((one, n) => one.at(n ? Math.min(second, area.right - one.wide) : area.left, top)) }
  return [beside, ...['left', 'right'].map(align => {
    const one = list(page, { wide: area.wide * 0.7, align, size, big: 2.1 })
    return { high: one.high, at: top => one.at(align === 'left' ? area.left : area.right, top) }
  })]
}

/** Latin letters that climb the side. */
function climbing(page, set, size, side, area) {
  const leading = (set.cap + 0.18) * size, up = set.lines[0].up * size
  const deep = up + leading * (set.lines.length - 1) + Math.max(...set.lines.map(line => line.down)) * size * (set.lines.length > 1 ? 1 : 0.3)
  const start = side === 'left' ? area.left + up : area.right - deep + up
  const rows = set.lines.map((line, n) => ({ text: line.text, size, x: start + n * leading, y: area.bottom + line.before * size }))
  const boxes = set.lines.map((line, n) => [start + n * leading - line.up * size, area.bottom - (line.long - line.before) * size, start + n * leading + line.down * size * 0.3, area.bottom])
  return { deep, block: { role: 'title', words: set.words, voice: page.voice, way: 'up', align: 'left', loud: false, rows, boxes } }
}

/** Columns from right to left: the title, then what it is about, then when and where at its foot. */
function hanging(page, set, size, side, end, area) {
  const tiny = Math.max(smallest(page) * 1.05, Math.min(size * 0.24, 3.6 * page.u)), pitch = size * 1.12, thin = tiny * 1.7
  const text = page.weight < 0.45 ? page.voice : plainOf(page.voice), stack = stackOf(text, page.script)
  const columnsOf = role => page.words[role].split('\n').map(line => ({ role, text: line, long: measure(line, stack, 'down').long * tiny }))
  const first = page.words.line ? columnsOf('line') : [], last = ['when', 'where', 'by'].filter(role => page.words[role]).flatMap(columnsOf)
  const longest = Math.max(...set.lines.map(line => line.long)) * size
  const high = Math.max(longest, ...first.map(one => one.long + size * 0.5), ...last.map(one => one.long))
  const wide = set.lines.length * pitch + (first.length + last.length ? size * 0.12 : 0) + (first.length + last.length) * thin
  const right = side === 'right' ? area.right : area.left + wide, top = end === 'top' ? area.top : area.bottom - high
  const column = (n, long, y, size, line) => ({ row: { text: line, size, x: n, y }, box: [n - size * 0.48, y, n + size * 0.48, y + long] })
  const block = (role, words, voice, columns) => ({ role, words, voice, way: 'down', align: 'left', loud: false, rows: columns.map(one => one.row), boxes: columns.map(one => one.box) })
  const blocks = [block('title', set.words, page.voice, set.lines.map((line, n) => column(right - pitch * n - size / 2, line.long * size, top + (n ? size * 0.55 : 0) * (set.lines.length > 1 && longest - line.long * size > size * 0.5 ? 1 : 0), size, line.text)))]
  let x = right - set.lines.length * pitch - size * 0.12 - thin / 2
  for (const [group, foot] of [[first, false], [last, true]]) for (const role of new Set(group.map(one => one.role))) {
    const own = group.filter(one => one.role === role)
    blocks.push(block(role, page.words[role], text, own.map((one, n) => column(x - n * thin, one.long, foot ? top + high - one.long : top + size * 0.5, tiny, one.text))))
    x -= own.length * thin
  }
  return blocks
}

/** Where the ink of a block lies, line by line. */
function boxesOf(script, block) {
  const stack = stackOf(block.voice, script), way = block.way === 'down' ? 'down' : 'across'
  return block.rows.flatMap(({ text, size, x, y }) => {
    const { long, up, down, before, after } = measure(text, stack, way, block.loud), end = long * size
    if (block.way === 'down') return [[x - size * 0.48, y, x + size * 0.48, y + end]]
    if (block.way === 'up') return [[x - up * size, y - end, x + down * size * 0.3, y]]
    const box = [x + before * size, y - up * size, x + end - after * size, y + down * size]
    return block.behind ? lettersOf(box, [...text].length) : [box]
  })
}

/** What a poster costs as it stands. Words on each other, over the edge or over the figure cost more than any other flaw. */
function judged({ scene, voices }, { paper, canvas, at, script, voice, blocks }) {
  const ground = groundOf({ scene, script }, { paper, canvas, at, behind: blocks.some(block => block.behind) })
  return ground.judge(blocks.filter(block => block.rows.length).map(block => ({ ...block, boxes: boxesOf(script, block) })), voices[voice]?.weight ?? 0.6)
}

const WORSE = 3

/**
 * A poster after its words or its typeface have changed. Every line stays where it is as long as that is good. If not, the same look is
 * made anew; `byHand` says that the person has put lines in places of their own, and then they only get smaller until they fit.
 */
export function reworded(page, was, { number, words, voice = was.voice, byHand }) {
  const all = {}
  for (const [n, block] of was.blocks.entries()) all[block.role] = n === number ? words.trim() : block.words
  const said = Object.values(all).join(''), script = scriptOf(said, page.language)
  if (script === 'latin' && !writes(voice, script, said)) voice = HERE
  const other = script !== was.script || voice !== was.voice
  const like = share => ({
    ...was, script, voice, blocks: was.blocks.map((block, n) => {
      if (!block.rows.length || !other && n !== number) return block
      const small = n === number || block.role === 'title' ? share : 1
      return retold({ ...was, script }, { ...block, voice: isPlain(block.voice) ? plainOf(voice) : voice, rows: block.rows.map(row => ({ ...row, size: row.size * small })) }, all[block.role])
    })
  })
  const same = like(1), most = judged(page, was) + WORSE
  if (!other && !was.blocks[number].apart && judged(page, same) <= most) return same
  if (!byHand && all.title) {
    const speaks = writes(voice, script, said)
    const [again] = ranked({ ...page, words: { line: '', when: '', where: '', by: '', ...all }, look: was.look, paper: was.paper, voice: speaks ? voice : '', count: 1 })
    if (again) return withInks(again, was)
  }
  return [1, 0.85, 0.72, 0.6, 0.5, 0.4, 0.3].map(like).reduce((best, one) => judged(page, one) < judged(page, best) - 0.5 ? one : best)
}

/** The same poster with other words for several of its lines. A line it did not have needs a place, so the same look is made anew for it. */
export function saying(page, was, words) {
  const has = role => was.blocks.some(block => block.role === role), said = role => words[role] ?? ''
  if (ROLES.some(role => said(role) && !has(role))) {
    const [again] = compose({ ...page, words: Object.fromEntries(ROLES.map(role => [role, said(role)])), look: was.look, paper: was.paper, voice: was.voice, count: 1 })
    return again ? withInks(again, was) : null
  }
  return ROLES.reduce((poster, role) => {
    const number = poster.blocks.findIndex(block => block.role === role)
    return number < 0 || poster.blocks[number].words === said(role) ? poster : reworded(page, poster, { number, words: said(role) })
  }, was)
}

const withInks = ({ cost, ...again }, was) => ({ ...again, blocks: again.blocks.map(block => {
  const before = was.blocks.find(one => one.role === block.role)
  return before?.inkByHand ? { ...block, ink: before.ink, inkByHand: true } : before && was.paper && was.paper === again.paper ? { ...block, ink: before.ink } : block
}) })

/** New words in the same place: as large as before where they fit, broken anew, held at the edge they were aligned to. */
export function retold(composition, block, words) {
  const { script } = composition
  if (block.way === 'up' && isTall(words)) block = laidDown(block, script)
  const stack = stackOf(block.voice, script), way = block.way === 'down' ? 'down' : 'across'
  const size = Math.max(...block.rows.map(row => row.size)), [canvasWide, canvasHigh] = composition.canvas
  const lengths = block.rows.map(row => measure(row.text, stack, way, block.loud).long * row.size)
  const width = text => measure(text, stack, way, block.loud).long
  const text = words.trim()
  if (!text) return { ...block, words: '', rows: [] }
  const least = block.role === 'title' ? Math.max(...lengths) : Math.max(...lengths, canvasWide * 0.5)
  const parts = text.split('\n').flatMap(line => {
    const said = dressed(line, script, block.role), all = script === 'latin' && block.role === 'when' ? halves(said) : pieces(said, script)
    let count = 1
    while (count < all.length && Math.max(...broken(all, count, width).map(width)) * size > least * 1.04) count++
    return broken(all, count, width)
  })
  const longest = Math.max(...parts.map(width)), first = block.rows[0]
  const limit = way === 'down' ? canvasHigh - first.y : block.way === 'up' ? first.y : canvasWide * 0.96
  const own = Math.min(size, limit / longest)
  const pitch = block.rows.length > 1 && !block.apart ? Math.abs(way === 'down' || block.way === 'up' ? block.rows[1].x - first.x : block.rows[1].y - first.y) / size : way === 'down' ? 1.2 : capOf(stack) + 0.24
  const right = Math.max(...block.rows.map((row, n) => row.x + lengths[n]))
  const rows = parts.map((line, n) => {
    if (way === 'down') return { text: line, size: own, x: first.x - n * pitch * own, y: first.y }
    if (block.way === 'up') return { text: line, size: own, x: first.x + n * pitch * own, y: first.y }
    const long = width(line) * own
    const x = block.align === 'right' ? right - long : first.x
    return { text: line, size: own, x: Math.max(0, Math.min(x, canvasWide - long)), y: first.y + n * pitch * own }
  })
  return { ...block, words: text, apart: undefined, rows }
}

/** Letters that climb the side become a column, because Chinese and Japanese are not read lying down. */
function laidDown(block, script) {
  const boxes = boxesOf(script, block), top = Math.min(...boxes.map(box => box[1])), first = block.rows[0]
  return { ...block, way: 'down', rows: block.rows.map((row, n) => ({ ...row, x: first.x + (block.rows.length - 1 - n) * row.size * 1.12, y: top })) }
}

export { W }
