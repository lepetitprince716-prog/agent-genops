import { ROLES, broken, dressed, halves, isTall, pieces, scriptOf } from './words.js'
import { HERE, capOf, clearing, isPlain, measure, plainOf, stackOf, writes } from './type.js'
import { Ground, alike, framing, lit, papers as coloured } from './ground.js'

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
/** Looks in which a title comes apart. They are made when somebody asks for one. A column is no title taken apart where a script knows columns. */
const APART = ['tower', 'apart']
/** Looks that stand in the picture itself. They are the best there is on a clear sky, and else nothing beside those on paper. */
const ON_PICTURE = ['open', 'wall']
/** Looks that not every script or every shape of picture can have. Another one comes where they are asked for and cannot stand. */
const PARTIAL = ['gallery', 'spine']

/** Chinese and Japanese stand in columns as naturally as across. */
const columnar = script => ['hans', 'hant', 'ja'].includes(script)

const groundOf = ({ scene, script, weight }, more) => new Ground(scene, { dense: script !== 'latin', heavy: weight > 0.65, ...more })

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
  const found = [], free = looks.filter(name => !(bare && PAPERED.includes(name))), whole = free.filter(name => !APART.includes(name) || name === 'tower' && columnar(script))
  const tried = sheet ? [['sheet']] : look ? [[look]] : [whole, free.filter(name => !whole.includes(name))]
  for (const names of tried) for (const name of found.length ? [] : names) {
    if (name === 'behind' && !scene.grid.cutout) continue
    const fit = LOOKS[name].filter(one => wanted.includes(one))
    const ranked = (fit.length ? fit : wanted).map((one, place) => ({ one, cost: unlike(voices[one].mood, scene.mood) + place * 0.12 + (one === 'round' && FINE[one] === script ? 0.4 : 0) })).sort((a, b) => a.cost - b.cost)
    for (const { one, cost } of ranked.slice(0, look ? 6 : 4)) {
      for (const best of made(name, { ...page, voice: one, weight: weightIn(voices, one, script) })) found.push({ ...best, cost: best.cost + cost * 1.6 - (name === like ? 1 : 0) })
    }
  }
  return chosen(found, count, Boolean(look), Boolean(voice)).map(({ form, ...one }) => one)
}

const unlike = (mood, picture) => mood ? 0.35 * Math.abs(mood.graphic - picture.graphic) + 0.3 * Math.abs(mood.dark - picture.dark) + 0.5 * Math.abs(mood.colour - picture.colour) + 0.6 * Math.max(0, picture.busy - mood.busy) : 0

/** Voices that are heavy in all scripts but this one. */
const FINE = { round: 'hant', cut: 'ko' }
const weightIn = (voices, voice, script) => FINE[voice] === script ? 0.55 : voices[voice]?.weight ?? 0.6

/** Voices that look like one another from afar. */
const HEAVY = ['loud', 'cut', 'round']

/** The best first. Every further one should look and speak differently, unless what is different is much worse. */
function chosen(found, count, oneLook, oneVoice) {
  const picked = []
  while (picked.length < count && found.length) {
    const near = (one, other) => (oneLook ? 0 : (other.look === one.look ? (other.form === one.form ? 5 : 1.8) + (other.paper === one.paper ? 0.4 : 0) : 0) + (alike(other.paper, one.paper) ? one.paper ? 2 : 5 : 0)) + (oneVoice ? 0 : other.voice === one.voice ? 2.2 : HEAVY.includes(other.voice) && HEAVY.includes(one.voice) ? 0.6 : 0)
    const worth = one => one.cost + picked.reduce((sum, other) => sum + near(one, other), 0)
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
    cost: cost + ground.pale(blocks) + unruly(look, ground, blocks), form, look, voice: page.voice, script: page.script, canvas: ground.canvas, at: ground.at, tall: page.scene.tall, paper: ground.paper,
    blocks: blocks.map(({ boxes, ...block }) => block)
  }
}

/** What a poster loses beyond its place: black and white beside each other, and over a picture a title that is small or hardly larger than the date, or ground that is not calm. */
function unruly(look, ground, blocks) {
  const both = [ground.scene.inks.light, ground.scene.inks.dark].every(ink => blocks.some(block => block.ink === ink)) ? 2 : 0
  const title = blocks.find(block => block.role === 'title')
  if (!ON_PICTURE.includes(look) && title.way !== 'down' || ground.paper) return both
  const largest = block => Math.max(...block.rows.map(row => row.size))
  const rank = largest(title) / Math.max(1, ...blocks.filter(block => block !== title).map(largest))
  // two calm halves, night and snow, are no calm ground for a line that crosses them
  const calm = ground.unrest(title.boxes) < 0.02 && ground.contrast(title.ink, title.boxes, 0.02) >= 3
  const small = Math.max(0, Math.log2((ground.dense ? 0.13 : 0.1) * Math.sqrt(W * ground.scene.tall) / largest(title)))
  return both + 3 * Math.max(0, 1.7 - rank) + (ground.dense ? 5 : 3) * small + (calm ? -1 : 4)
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
  const loud = columnar(script) && page.weight > 0.6
  const paragraphs = titleParts(page)
  const width = text => measure(text, stack, way, loud).long
  const lines = paragraphs.length > 1 ? paragraphs.map(parts => parts.join('').trim()) : broken(paragraphs[0], count, width)
  const letters = lines.map(text => [...text].length)
  const lonely = paragraphs.length < 2 && script !== 'latin' && Math.min(...letters) === 1 && lines.length > 1 ? way === 'down' ? 9 : 1.4 : ['latin', 'ko'].includes(script) && lines.length > 1 && width(lines.at(-1)) < 0.4 * Math.max(...lines.map(width)) ? 0.9 : 0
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

/** How far the lines of a title stand apart: `air` between the capitals of one and the feet of the other, a little less between letters that fill a square. */
const leadingOf = (page, set, air) => page.script === 'latin' ? Math.max(set.cap + air, ...set.lines.slice(1).map((line, n) => clearing(set.lines[n].text, line.text, set.stack))) : 0.86 + air

/** The longest line is as wide as the measure. A title keeps one size, or it reads as two. */
const filling = (page, set, wide, most) => stacked(page, set, Math.min(wide / Math.max(...set.lines.map(inked)), most), 'left', leadingOf(page, set, 0.21))

const moved = ({ block }, x, y) => ({ ...block, rows: block.rows.map(({ box, ...row }) => ({ ...row, x: row.x + x, y: row.y + y })), boxes: block.rows.map(({ box: [left, top, wide, high] }) => [left + x, top + y, left + x + wide, top + y + high]) })

/** Who says the date. Small capitals of a black letter are riddles, and so are the heaviest and the brushed Hangul when they are small, so there the plain voice does. */
const dated = page => page.script === 'latin' && page.voice === 'tale' || page.script === 'ko' && ['loud', 'cut'].includes(page.voice) ? 'plain' : page.voice

/** One of the small texts, broken where it has to be. */
function small(page, role, size, wide, align, strong) {
  const voice = strong ? dated(page) : page.weight < 0.45 ? page.voice : plainOf(page.voice)
  const stack = stackOf(voice, page.script)
  const width = text => measure(text, stack).long * size
  const latin = page.script === 'latin'
  const lines = page.words[role].split('\n').flatMap(line => {
    const said = dressed(line, page.script, role), parts = role === 'when' ? halves(said, page.script) : pieces(said, page.script)
    let count = 1
    while (count < parts.length && Math.max(...broken(parts, count, width).map(width)) > wide) count++
    return broken(parts, count, width).map((part, n, all) => latin && n < all.length - 1 ? part.replace(/[,，、]$/, '') : part)
  })
  const set = { stack, loud: false, words: page.words[role], lines: lines.map(text => { const { hang, ...line } = measure(text, stack); return { text, ...line, before: hang[0] || (latin ? line.before : 0), after: hang[1] } }) }
  const leading = page.script === 'latin' ? strong ? 1.02 : 1.24 : strong ? 1.12 : 1.45
  const built = stacked({ ...page, voice }, set, size, align, leading)
  built.block.role = role
  built.fits = Math.max(...set.lines.map(line => line.long * size)) <= wide * 1.02
  return built
}

function room(page, share = 4.6) {
  const [left, top, right, bottom] = page.scene.frame
  const m = share * page.u * (right - left > 990 ? 1 : 0.8)
  return { left: left + m, top: top + m, right: right - m, bottom: bottom - m, wide: right - left - 2 * m, high: bottom - top - 2 * m, m }
}

const shrunk = (size, wanted) => 1.5 * Math.max(0, Math.log2(wanted / size))

const BUILDERS = {
  /** In the emptiest part of the picture, as large as it allows. */
  open(page) {
    const ground = groundOf(page), area = room(page), found = [], most = (page.script === 'latin' ? 30 : 36) * page.u
    // letters that fill a square carry a sky alone, so they may be larger
    const small = size => page.script === 'latin' ? shrunk(size, 21 * page.u) : Math.max(0, shrunk(size, 30 * page.u) - 0.5)
    for (const count of counts(page)) {
      const set = titled(page, count)
      const longest = Math.max(...set.lines.map(line => line.long))
      const leading = leadingOf(page, set, 0.2) * (page.weight > 0.6 ? 1 : 1.08)
      const full = Math.min(area.wide / longest, area.high * 0.62 / (count * leading), most)
      for (const s of [1, 0.85, 0.72, 0.6, 0.5, 0.41]) {
        const size = full * s
        if (size < 4.5 * page.u) continue
        for (const align of ['left', 'right']) {
          const title = stacked(page, set, size, align, leading)
          const facts = credits(page, { wide: Math.max(area.wide * 0.55, Math.min(title.wide, area.wide)), align, size: Math.max(3.5 * page.u, Math.min(size * 0.2, 3.6 * page.u)), flush: title.wide })
          const x = align === 'left' ? area.left : area.right - title.wide, edge = align === 'left' ? area.left : area.right
          const gap = page.script === 'latin' ? Math.max(size * 0.24, 2.2 * page.u) : Math.max(size * 0.32, 4 * page.u)
          const together = title.high + (facts.empty ? 0 : gap + facts.high)
          for (const step of range(9, n => n / 8)) {
            const top = area.top + (area.bottom - area.top - together) * step
            const cost = small(size) + set.lonely + (step % 1 ? 0.22 : 0) + (align === 'right' ? 0.1 : 0) + (facts.fits ? 0 : 1)
            if (together <= area.high) found.push({ ground, cost, blocks: [moved(title, x, top), ...facts.at(edge, top + title.high + gap)] })
            if (facts.empty || step % 1 || title.high + facts.high + gap * 3 > area.high) continue
            const y = step ? area.bottom - title.high : area.top
            for (const other of page.script === 'latin' ? [edge] : [area.left, area.right]) {
              const far = credits(page, { wide: area.wide * 0.6, align: other === area.left ? 'left' : 'right', size: 3.5 * page.u })
              found.push({ ground, cost: small(size) + set.lonely + 0.12, blocks: [moved(title, x, y), ...far.at(other, step ? area.top : area.bottom - far.high)] })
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
        const title = filling(page, set, area.wide * s, 46 * page.u)
        const { size } = title.block.rows[0]
        if (title.high > area.high * 0.7 || size < 6 * page.u) continue
        const [first, ...others] = columns(page, area)
        for (const step of range(7, n => n / 6)) for (const facts of [first, ...others]) for (const above of facts.high ? [false, true] : [false]) {
          const free = area.high - title.high - facts.high - 3 * page.u
          if (free < 0) continue
          const top = area.top + (above ? facts.high + 3 * page.u : 0) + free * step
          for (const x of s < 1 ? [area.left, area.right - title.wide] : [area.left])
            found.push({ ground, cost: shrunk(size, 13 * page.u) + set.lonely + (step % 1 ? 0.35 : 0) + (1 - s) * 0.8 + (above ? 1.5 : 0), blocks: [moved(title, x, top), ...facts.at(above ? area.top : area.bottom - facts.high)] })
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
            const facts = credits(page, { wide: area.wide - block.deep - 4 * page.u, align: side === 'left' ? 'right' : 'left', size: 3.5 * page.u })
            const edge = side === 'left' ? area.right : area.left
            found.push({ ground, cost: shrunk(size, 16 * page.u) + (side === 'right' ? 0.15 : 0) + (facts.fits ? 0 : 1), blocks: [block.block, ...facts.at(edge, other === 'top' ? area.top : area.bottom - facts.high)] })
          }
          continue
        }
        const title = hanging(page, set, size), x = side === 'right' ? area.right - title.wide : area.left, cost = shrunk(size, 15 * page.u) + set.lonely + (side === 'left' ? 0.2 : 0)
        for (const align of ['left', 'right']) {
          const facts = credits(page, { wide: 0.6 * area.wide, align, size: 3.5 * page.u })
          if (!facts.fits) continue
          const under = align === 'left' ? x : x + title.wide, corner = align === 'left' ? area.left : area.right
          for (const step of facts.empty ? [0, 0.5, 1] : [0, 1]) {
            const high = title.high + (facts.empty ? 0 : 5 * page.u + facts.high), top = area.top + (area.high - high) * step
            found.push({ ground, cost: cost + step * 0.2, blocks: [moved(title, x, top), ...facts.at(under, top + title.high + 5 * page.u)] })
          }
          if (!facts.empty) found.push({ ground, cost: cost + 0.1, blocks: [moved(title, x, area.top), ...facts.at(corner, area.bottom - facts.high)] })
        }
      }
    }
    return found.filter(option => option.blocks.every(block => block.boxes.every(([left, top, right, bottom]) => left > area.left - 2 && right < area.right + 2 && top > area.top - 2 && bottom < area.bottom + 2)))
  },

  /** The words stand apart from each other, with the picture between them. */
  apart(page) {
    const ground = groundOf(page), area = room(page, 5), found = [], solid = !['latin', 'ko'].includes(page.script)
    const letters = [...page.words.title.replace(/\s/g, '')]
    const facts = (align, wide = 0.5) => credits(page, { wide: area.wide * wide, align, size: 3.5 * page.u })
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
    page = { ...page, u: Math.sqrt(page.sheet ? page.sheet[0] * page.sheet[1] : W * (page.scene.tall + 420)) / 100 }
    const { scene, u } = page, tight = Boolean(page.sheet), m = (tight ? 4 : 5) * u, found = [], beside = page.sheet?.[0] > W, given = page.sheet && (beside ? page.sheet[1] : page.sheet[1] - scene.tall)
    const left = beside ? W + m : m, right = (beside ? page.sheet[0] : W) - m, from = beside ? 0 : scene.tall
    const papers = papersOf(page)
    if (beside && page.sheet[1] > scene.tall + 1) return corner(page, papers)
    for (const count of counts(page).filter(count => count < 4)) for (const s of given ? [1, 0.8, 0.62, 0.48, ...page.script === 'latin' ? [] : [0.42, 0.37]] : [1]) {
      const set = titled(page, count), wide = (right - left) * s
      const title = page.weight > 0.6 ? filling(page, set, wide, (page.script === 'latin' || given ? 40 : 47) * u) : stacked(page, set, Math.min(wide / Math.max(...set.lines.map(line => line.long)), 26 * u), 'left', leadingOf(page, set, 0.24))
      const { size } = title.block.rows[0]
      const [across, under] = columns(page, { left, right, wide: right - left }, given ? 0 : title.wide), facts = beside && under || across
      const needed = title.high + (facts.high ? facts.high + 4 * u : 0) + 2 * m, tall = given || needed
      if (needed > tall || !given && tall > scene.tall * 1.05 || size < (tight ? 5 : 6) * u) continue
      papers.forEach((paper, place) => {
        const ground = groundOf(page, { paper, canvas: beside ? page.sheet : [W, from + tall] })
        found.push({ ground, cost: 2.4 + place * 0.12 + set.lonely + shrunk(size, 12 * u) + 0.8 * Math.max(0, tall / scene.tall - 0.5) + (tall - needed) / tall + (given ? 0 : long(page, (from + tall) / W)) + (count > 2 ? 0.7 : 0) + (tight && page.script !== 'latin' ? 2 * (1 - title.wide / (right - left)) : 0), blocks: [moved(title, left, from + m), ...facts.at(from + tall - m - facts.high)] })
      })
    }
    if (tight) return [...found, ...(beside ? climbs : abreast)(page, papers, m), ...beside && page.script !== 'latin' ? flanked(page, papers, m) : []]
    return given ? found : [...found, ...corner(page, papers)]
  },

  /** The picture hangs in wide pale paper. A fine title stands under it, small and sure of itself, and everything begins at its left edge. */
  gallery(page) {
    if (columnar(page.script)) return scroll(page)
    const { scene } = page, found = [], tall = scene.tall
    const margin = 0.13 * Math.sqrt(W * Math.max(tall, W)), wide = W + 2 * margin, u = Math.sqrt(wide * (tall + 4 * margin)) / 100
    const words = { ...page, u }, paper = page.paper || framing(scene.inks)
    for (const count of counts(page).filter(count => count < 4)) {
      const set = titled(page, count), leading = leadingOf(page, set, 0.34)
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
    if (page.scene.tall < 0.95 * W) return []
    if (page.script !== 'latin') return pillar(page)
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

/** How many lines a person wrote as one are broken. The date does not count: day and hour may stand under each other. */
const torn = (page, facts) => facts.at(0, 0).filter(block => block.role !== 'when').reduce((sum, block) => sum + block.rows.length - page.words[block.role].split('\n').length, 0)

/** A strip of coloured paper at the right over the full height: the title hangs in it from the top, date and place stand across at its foot, and both are as wide as each other. */
function pillar(page) {
  const { tall } = page.scene, found = []
  // Korean stands upright in one column or not at all: nobody could tell which of two comes first
  if (page.script === 'ko' && [...page.words.title].length > 8) return found
  for (const count of page.script === 'ko' ? [1] : counts(page).filter(count => count < 4)) for (const column of [18, 20, 22, 24, 27, 30]) {
    const set = titled(page, count, 'down'), u = Math.sqrt((W + 1.33 * column * 14) * tall) / 100, m = 4.6 * u, facts = credits({ ...page, u }, { wide: column * u, size: 3.5 * u })
    const one = hanging(page, set, 1), size = Math.min((tall - 2 * m - (facts.empty ? 0 : facts.high + 6.5 * u)) / one.high, column * u / one.wide)
    if (!facts.fits || size < 8 * u) continue
    const title = hanging(page, set, size), foot = credits({ ...page, u }, { wide: column * u, size: 3.5 * u, flush: title.wide }), inner = Math.max(title.wide, foot.wide), strip = inner + 2 * m
    if (strip > 0.55 * W) continue
    papersOf(page).forEach((paper, place) => {
      const ground = groundOf(page, { paper, canvas: [W + strip, tall] })
      found.push({ ground, cost: 1.3 + set.lonely + place * 0.12 + shrunk(size, 22 * u) + 0.25 * (count - 1) + 0.5 * torn(page, foot) + (foot.empty ? 0 : 1.6 * Math.abs(title.wide - foot.wide) / inner), blocks: [moved(title, W + m, m), ...foot.at(W + m, tall - m - foot.high)] })
    })
  }
  return found
}

/** The picture in wide pale paper, as a scroll hangs. A fine title stands upright: beside a tall picture, below a wide one. Date and place begin at the picture's left edge. */
function scroll(page) {
  const { tall, inks } = page.scene, paper = page.paper || framing(inks), found = [], beside = tall > 0.95 * W
  const margin = 0.13 * Math.sqrt(W * Math.max(tall, W)), u = Math.sqrt((W + 2.8 * margin) * (tall + 4 * margin)) / 100, words = { ...page, u }
  for (const count of counts(page).filter(count => count < 4)) for (const large of [13, 11, 9.5, 8, 7]) {
    if (beside && large > 11) continue
    const set = titled(page, count, 'down'), title = hanging(page, set, large * u, 0.45), facts = credits(words, { wide: beside ? W : W - title.wide - 6 * u, size: 4 * u, big: 1.35 })
    if (!facts.fits || beside && title.high > tall) continue
    const gap = 0.62 * margin, right = margin + W, below = margin + tall + gap
    const wide = beside ? right + gap + title.wide + 0.8 * margin : right + margin, high = beside ? below + facts.high + (facts.empty ? margin - gap : margin) : below + Math.max(title.high, facts.high) + margin
    const ground = groundOf(page, { paper, canvas: [wide, high], at: [margin, margin] })
    found.push({ ground, cost: 1.5 + set.lonely + (page.weight > 0.45 ? 1 : 0) + shrunk(large, beside ? 11 : 13) + 0.3 * (count - 1) + (beside ? 0 : 3 * Math.max(0, high / wide - 1.42)), blocks: [moved(title, beside ? right + gap : right - title.wide, beside ? margin : below), ...facts.at(margin, high - margin - facts.high)] })
  }
  return found
}

/** Paper beside the picture on a sheet of a given shape: the title climbs it where across it would be small, or find no room. */
function climbs(page, papers, m) {
  if (page.script !== 'latin') return hangs(page, papers, m)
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

/** The same for titles that stand in columns: from the top at the right, with date and place at the foot, under them or beside them at the left. */
function hangs(page, papers, m) {
  const { u } = page, [wide, tall] = page.sheet, room = wide - W - 2 * m, found = [], korean = page.script === 'ko'
  if (korean && [...page.words.title].length > 8) return found
  for (const count of korean ? [1] : counts(page).filter(count => count < 4)) for (const under of [true, false]) {
    const set = titled(page, count, 'down'), one = hanging(page, set, 1), most = credits(page, { wide: under ? room : room * 0.55, size: 3.7 * u })
    if (!most.fits || !under && most.empty) continue
    const size = Math.min((tall - 2 * m - (under && !most.empty ? most.high + 5 * u : 0)) / one.high, (under ? room : room - most.wide - 6 * u) / one.wide, 40 * u)
    if (size < 7 * u) continue
    const title = hanging(page, set, size), used = under ? Math.max(title.wide, most.wide) : room, x = W + m + (under ? 0 : room - title.wide)
    papers.forEach((paper, place) => found.push({
      ground: groundOf(page, { paper, canvas: page.sheet }), blocks: [moved(title, x, m), ...most.at(W + m, tall - m - most.high)],
      cost: 2.1 + place * 0.12 + set.lonely + shrunk(size, 16 * u) + 5 * Math.max(0, 0.75 - used / room) + (under ? 0 : 6 * Math.max(0, room - title.wide - most.wide - 14 * u) / room)
    }))
  }
  return found
}

/** A short title as high as the paper beside the picture, with date and place at its right on the same foot. */
function flanked(page, papers, m) {
  const { u } = page, [wide, tall] = page.sheet, room = wide - W - 2 * m, high = tall - 2 * m, facts = credits(page, { wide: 0.4 * room, size: 3.7 * u }), gap = 5 * u
  if (facts.empty || !facts.fits) return []
  const set = titled(page, 1), one = stacked(page, set, 1, 'left', 1), size = Math.min(high / one.high, (room - facts.wide - gap) / one.wide), title = stacked(page, set, size, 'left', 1)
  if (set.lines.length > 1 || title.high < 0.6 * high) return []
  return papers.map((paper, place) => ({
    ground: groundOf(page, { paper, canvas: page.sheet }), cost: 2.1 + place * 0.12 + shrunk(size, 16 * u) + 2 * (1 - title.high / high) + 2 * (1 - (title.wide + gap + facts.wide) / room),
    blocks: [moved(title, W + m, tall - m - title.high), ...facts.at(W + m + title.wide + gap, tall - m - facts.high)]
  }))
}

/** Paper below the picture on a sheet of a given shape: where it is low, date and place stand to the right of the title and hang from the same line. */
function abreast(page, papers, m) {
  const { u, scene } = page, high = page.sheet[1] - scene.tall - 2 * m, whole = W - 2 * m, facts = credits(page, { wide: 0.36 * whole, size: 3.5 * u })
  if (high > 0.4 * W || facts.empty || !facts.fits || facts.high > high) return []
  return counts(page).filter(count => count < 3).flatMap(count => {
    const set = titled(page, count), leading = leadingOf(page, set, 0.22), one = stacked(page, set, 1, 'left', leading), size = Math.min(0.58 * whole / one.wide, high / one.high, 34 * u)
    if (size < 6 * u) return []
    const title = stacked(page, set, size, 'left', leading), top = scene.tall + m
    return papers.map((paper, place) => ({
      ground: groundOf(page, { paper, canvas: page.sheet }), cost: 2.6 + place * 0.12 + set.lonely + shrunk(size, 12 * u) + 0.8 * (1 - Math.max(title.high, facts.high) / high),
      blocks: [moved(title, m, top), ...facts.at(m + 0.64 * whole, top)]
    }))
  })
}

/** Papers the words may stand on: the picture's own strongest colours, its dark and its light. */
const papersOf = ({ scene, paper, script }) => paper ? [paper] : [...new Set([...coloured((script === 'latin' ? scene : lit(scene)).inks), scene.inks.dark, scene.inks.paper])]

/** Date and place, what one has to know to come, larger than the rest. All of it begins at one edge, a line of it is one thing and only breaks after a comma. A date nearly as wide as `flush` is made just as wide. */
function credits(page, { wide, size, big = 1.45, align = 'left', roles = FACTS, flush = 0 }) {
  const items = []
  let y = 0, most = 0, fits = true
  for (const role of roles.filter(role => page.words[role])) {
    const strong = role === 'when', own = strong ? Math.max(size, Math.min(size * big, 0.99 * wide / widest(page, role))) : size
    let item = small(page, role, own, wide, align, strong)
    if (!strong && page.script !== 'latin' && item.block.rows.length > page.words[role].split('\n').length) {
      // a name that is a little too long stays whole and gets a little smaller
      const whole = small(page, role, own * CLOSER, wide, align)
      if (whole.block.rows.length < item.block.rows.length) item = whole
    }
    if (strong && page.script !== 'latin' && flush > 0.78 * item.wide && flush < 1.25 * item.wide && flush <= wide) {
      const same = small(page, role, own * flush / item.wide, wide * 1.01, align, strong)
      if (Math.abs(same.wide - flush) < 0.02 * flush && own * flush / item.wide >= size) item = same
    }
    if (items.length) y += size * (items.at(-1).role === 'line' ? 1 : 0.62)
    items.push({ item, y, role })
    y += item.high
    most = Math.max(most, item.wide)
    fits &&= item.fits
  }
  return { at: (x, top) => items.map(({ item, y }) => moved(item, align === 'left' ? x : x - item.wide, top + y)), wide: most, high: y, fits, empty: !items.length }
}

const CLOSER = 0.8

/** How wide the date comes at size 1 when it breaks where it may. */
const widest = (page, role) => Math.max(...page.words[role].split('\n').flatMap(line => halves(dressed(line, page.script, role), page.script)).map(text => measure(text.trim(), stackOf(dated(page), page.script)).long))

/** The title across the whole top of the paper, the small texts down its left side, and the picture running out to the lower right. */
function corner(page, papers) {
  const { scene, sheet } = page, said = FACTS.some(role => page.words[role]), side = sheet ? sheet[0] - W : said ? 470 : page.script === 'latin' ? 250 : even(scene.tall), wide = W + side, u = Math.sqrt(wide * (sheet ? sheet[1] : scene.tall + side)) / 100, m = (sheet ? 4.2 : 5) * u, found = []
  const words = { ...page, u }
  for (const count of counts(page).filter(count => count < 3)) {
    // two or three letters may be as large as they come, when they fill the paper
    const most = page.script === 'latin' ? 34 * u : Math.min((sheet ? 34 : 48) * u, ((sheet ? sheet[1] - scene.tall : 0.6 * scene.tall) - 1.9 * m) / (sheet ? 0.96 : 0.92))
    const set = titled(page, count), title = filling(page, set, wide - 2 * m, most), { size } = title.block.rows[0], needed = title.high + 1.9 * m, top = sheet ? sheet[1] - scene.tall : needed
    if (size < 8 * u || needed > top + 1 || !sheet && top > scene.tall * 0.62) continue
    const facts = credits(words, { wide: side - 1.6 * m, size: 3.7 * u })
    if (!facts.fits || facts.high + m > scene.tall - m) continue
    papers.forEach((paper, place) => {
      const ground = groundOf(page, { paper, canvas: [wide, top + scene.tall], at: [side, top] })
      found.push({ ground, form: 'corner', cost: 1.7 + place * 0.12 + set.lonely + shrunk(size, 15 * u) + (page.script === 'latin' ? 0 : torn(page, facts)) + (sheet ? 2 * (top - needed) / top + (page.script === 'latin' ? 0 : 2 * (1 - title.wide / (wide - 2 * m))) : page.script === 'latin' ? 0 : 8 * Math.max(0, 0.97 - title.wide / (wide - 2 * m)) + long(page, (top + scene.tall) / wide)), blocks: [moved(title, m, m), ...facts.at(m, top + scene.tall - m - facts.high)] })
    })
  }
  return found
}

/** A strip at the left as wide as the margin round the title, so that title and picture begin at one edge. */
const even = tall => range(4, n => n).reduce(side => 0.05 * Math.sqrt((W + side) * (tall + side)), 0)

/** What a poster costs that is longer than others: Latin ones from one point on, those in letters that fill a square little by little, because one more line makes them much larger. */
const long = ({ script }, shape) => script === 'latin' ? shape > 1.75 ? 1.5 : 0 : Math.min(1.5, 5 * Math.max(0, shape - 1.75))

const lettersOf = ([left, top, right, bottom], count) => range(count, n => [left + (right - left) * n / count, top, left + (right - left) * (n + 1) / count, bottom])

/** How much larger than the small texts a date is that stands alone under its title: as wide as the title if it can. */
function across(page, wide) {
  const { when } = page.words
  if (page.script === 'latin' || !when || when.includes('\n') || FACTS.some(role => role !== 'when' && page.words[role])) return 1.45
  const full = 0.985 * wide / measure(when, stackOf(dated(page), page.script)).long
  return full < 1.45 ? 1.45 : full > 2.9 ? 2.2 : full
}

/** The small texts as one list, below a title that is so wide. In letters that fill a square the date may also stand beside the rest. */
function columns(page, area, title = 0) {
  const size = 3.7 * page.u, all = credits(page, { wide: area.wide, size, big: title ? across(page, title / size) : 1.45 }), under = { high: all.high, at: top => all.at(area.left, top) }, others = FACTS.filter(role => role !== 'when')
  if (page.script === 'latin' || !page.words.when || !others.some(role => page.words[role])) return [under]
  const half = 0.5 * area.wide - 1.5 * page.u, whole = page.words.when.includes('\n') ? 0 : 0.98 * half / measure(page.words.when, stackOf(page.voice, page.script)).long / size
  const when = credits(page, { wide: half, size, big: whole > 1.3 ? Math.min(whole, 1.9) : 1.9, roles: ['when'] }), rest = credits(page, { wide: half, size, roles: others })
  if (!when.fits || !rest.fits) return [under]
  const second = area.left + Math.max(when.wide + 4 * page.u, 0.5 * area.wide)
  return [{ high: Math.max(when.high, rest.high), at: top => [...when.at(area.left, top), ...rest.at(Math.min(second, area.right - rest.wide), top)] }, under]
}

/** Latin letters that climb the side. */
function climbing(page, set, size, side, area) {
  const leading = leadingOf(page, set, 0.18) * size, up = set.lines[0].up * size
  const deep = up + leading * (set.lines.length - 1) + Math.max(...set.lines.map(line => line.down)) * size * (set.lines.length > 1 ? 1 : 0.3)
  const start = side === 'left' ? area.left + up : area.right - deep + up
  const rows = set.lines.map((line, n) => ({ text: line.text, size, x: start + n * leading, y: area.bottom + line.before * size }))
  const boxes = set.lines.map((line, n) => [start + n * leading - line.up * size, area.bottom - (line.long - line.before) * size, start + n * leading + line.down * size * 0.3, area.bottom])
  return { deep, block: { role: 'title', words: set.words, voice: page.voice, way: 'up', align: 'left', loud: false, rows, boxes } }
}

/** A title in columns, the first one at the right, with so much `air` between them. Returns the block with its top left corner at 0, 0. */
function hanging(page, set, size, air = 0.2) {
  const girth = Math.max(...set.lines.map(line => line.girth)), pitch = girth + air
  // the ink begins at the edge, and the letters of all columns keep their common rows
  const above = Math.min(...set.lines.map(line => line.before)) * size
  const wide = (girth + (set.lines.length - 1) * pitch) * size, high = Math.max(...set.lines.map(line => line.long)) * size - above
  const rows = set.lines.map((line, n) => { const x = wide - (girth / 2 + n * pitch) * size; return { text: line.text, size, x, y: -above, box: [x - girth * size / 2, 0, girth * size, line.long * size - above] } })
  return { wide, high, block: { role: 'title', words: set.words, voice: page.voice, way: 'down', align: 'left', loud: set.loud, rows } }
}

/** Where the ink of a block lies, line by line. */
function boxesOf(script, block) {
  const stack = stackOf(block.voice, script), way = block.way === 'down' ? 'down' : 'across'
  return block.rows.flatMap(({ text, size, x, y }) => {
    const { long, up, down, before, after, girth } = measure(text, stack, way, block.loud), end = long * size
    if (block.way === 'down') return [[x - size * girth / 2, y, x + size * girth / 2, y + end]]
    if (block.way === 'up') return [[x - up * size, y - end, x + down * size * 0.3, y]]
    const box = [x + before * size, y - up * size, x + end - after * size, y + down * size]
    return block.behind ? lettersOf(box, [...text].length) : [box]
  })
}

/** What a poster costs as it stands. Words on each other, over the edge or over the figure cost more than any other flaw. */
function judged({ scene, voices }, { paper, canvas, at, script, voice, blocks }) {
  const ground = groundOf({ scene, script, weight: weightIn(voices, voice, script) }, { paper, canvas, at, behind: blocks.some(block => block.behind) })
  const standing = blocks.filter(block => block.rows.length).map(block => ({ ...block, boxes: boxesOf(script, block) }))
  // words that began on paper stay on it
  const over = paper ? standing.flatMap(block => block.boxes).filter(box => ground.onPicture(box)).length : 0
  return ground.judge(standing, weightIn(voices, voice, script)) + 20 * over
}

const WORSE = 3

/** How much of its paper's width a title takes. On coloured paper it is set to fill it. */
const spread = ({ script, canvas, blocks }) => {
  const boxes = boxesOf(script, blocks.find(block => block.role === 'title'))
  return (Math.max(...boxes.map(box => box[2])) - Math.min(...boxes.map(box => box[0]))) / canvas[0]
}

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
  const slack = script !== 'latin' && !byHand && was.paper && was.look === 'sheet' && was.blocks[number].role === 'title' && spread(same) < 0.85 * spread(was)
  if (!other && !slack && !was.blocks[number].apart && judged(page, same) <= most) return same
  if (!byHand && all.title) {
    const speaks = writes(voice, script, said)
    const looks = was.paper && script !== 'latin' ? [was.look, 'sheet'] : [was.look]
    const again = looks.reduce((found, look) => {
      const made = found ? [] : ranked({ ...page, words: { line: '', when: '', where: '', by: '', ...all }, look, paper: was.paper, voice: speaks ? voice : '', count: slack ? 6 : 1 })
      return found ?? made.find(one => slack && one.at?.[0] > 0 === was.at?.[0] > 0) ?? made[0]
    }, undefined)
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
    const said = dressed(line, script, block.role), all = block.role === 'when' ? halves(said, script) : pieces(said, script)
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
