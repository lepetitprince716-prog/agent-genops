import { NARROW, isTall, scriptOf } from './words.js'

/** Faces are given by the server: `{ id, voice, scripts, url, weight, whole, ours, lacks }`. A voice speaks several scripts. Latin letters come from its Latin face, unless the face of the script is `whole`; one for `figures` lends its digits to all scripts. */
const known = new Map()
const loading = new Map()

export const learn = faces => faces.forEach(face => known.set(face.id, face))

/** Typefaces every computer has already, bold and plain, by the names its system gives them. With them a poster stands before anything is fetched. */
const SYSTEM = {
  latin: [['Bahnschrift Bold', 'Segoe UI Bold', 'HelveticaNeue-Bold', 'Arial Bold', 'Arial-BoldMT', 'NotoSans-Bold', 'DejaVu Sans Bold', 'LiberationSans-Bold'], ['Segoe UI', 'HelveticaNeue', 'Arial', 'ArialMT', 'NotoSans-Regular', 'DejaVu Sans', 'LiberationSans']],
  hans: [['Microsoft YaHei Bold', 'Microsoft YaHei UI Bold', 'PingFangSC-Semibold', 'NotoSansCJKsc-Bold', 'SourceHanSansSC-Bold', 'WenQuanYiMicroHei'], ['Microsoft YaHei', 'Microsoft YaHei UI', 'PingFangSC-Regular', 'NotoSansCJKsc-Regular', 'SourceHanSansSC-Regular', 'WenQuanYiMicroHei']],
  hant: [['Microsoft JhengHei Bold', 'Microsoft JhengHei UI Bold', 'PingFangTC-Semibold', 'NotoSansCJKtc-Bold'], ['Microsoft JhengHei', 'Microsoft JhengHei UI', 'PingFangTC-Regular', 'NotoSansCJKtc-Regular']],
  ja: [['Yu Gothic Bold', 'YuGothic-Bold', 'Meiryo Bold', 'HiraginoSans-W7', 'NotoSansCJKjp-Bold'], ['Yu Gothic Medium', 'YuGothic-Medium', 'Meiryo', 'HiraginoSans-W4', 'NotoSansCJKjp-Regular']],
  ko: [['Malgun Gothic Bold', 'AppleSDGothicNeo-Bold', 'NotoSansCJKkr-Bold'], ['Malgun Gothic', 'AppleSDGothicNeo-Regular', 'NotoSansCJKkr-Regular']]
}
export const HERE = 'here', HERE_PLAIN = 'here_plain'
export const HERE_VOICES = { [HERE]: { weight: 0.8, mood: { graphic: 0.5, dark: 0.5, colour: 0.5, busy: 0.6 } }, [HERE_PLAIN]: { weight: 0.5 } }
export const plainOf = voice => voice === HERE ? HERE_PLAIN : 'plain'
export const isPlain = voice => ['plain', HERE_PLAIN].includes(voice)
learn(Object.entries(SYSTEM).flatMap(([script, both]) => both.map((names, at) => ({ id: `${[HERE, HERE_PLAIN][at]}-${script}`, voice: [HERE, HERE_PLAIN][at], scripts: [script], names }))))
export const faceFor = (voice, script) => [...known.values()].find(face => face.voice === voice && face.scripts.includes(script))

/** What the faces of the pack were cut to, as `make_fonts.py` says. `lacks` of a face are the letters its makers never drew. */
const CUT = /^[\s!-~¡£©ª«®°·º»¿À-ňŊ-ž–—‘’‚“”„•…‹›€−]*$/u
/** Whether a voice can write all of these words itself. Letters out of two typefaces in one title look like a mistake. */
export const writes = (voice, script, text) => {
  const face = faceFor(voice, script)
  return Boolean(face) && (!face.ours || CUT.test(text) && ![...text].some(letter => face.lacks.includes(letter)))
}

export const family = id => `letters-${id}`

export function stackOf(voice, script) {
  const plain = plainOf(voice), latin = faceFor(voice, 'latin') ?? faceFor(plain, 'latin')
  const own = script === 'latin' ? null : faceFor(voice, script) ?? faceFor(plain, script)
  return [faceFor(voice, 'figures'), ...(own?.whole ? [own, latin] : [latin, own])].filter(Boolean)
}

export const css = stack => stack.map(face => `"${family(face.id)}"`).join(', ')

/** A variable face is announced for one weight only and stands at it whatever is asked for, so every face of a stack has its own. */
export const weightOf = () => 400

export function load(face) {
  if (!loading.has(face.id)) {
    const font = new FontFace(family(face.id), face.names ? face.names.map(name => `local("${name}")`).join(', ') : `url("${face.url}")`, { weight: face.weight ? `${face.weight}` : '1 1000', ...(face.scripts.includes('figures') ? { unicodeRange: 'U+30-39' } : {}) })
    document.fonts.add(font)
    loading.set(face.id, font.load().catch(error => { loading.delete(face.id); document.fonts.delete(font); throw error }))
  }
  return loading.get(face.id)
}

export const needed = (words, voices, language) => {
  const text = Object.values(words).join('')
  const script = scriptOf(text, language)
  return [...new Set(voices.flatMap(voice => [plainOf(voice), voice]).flatMap(voice => stackOf(voice, script)))]
}

/** Digits stand on the line, all of one height, also in faces whose own hang below it. */
const FEATURES = { across: '"palt", "kern", "lnum"', down: '"vpal", "vkrn", "lnum"' }
const ruler = document.createElement('div')
ruler.style.cssText = `position:absolute; visibility:hidden; white-space:pre; font-size:1000px; line-height:1; width:max-content; contain:layout style`
// letters this large would make the page around them scroll
const drawer = document.createElement('div')
drawer.style.cssText = 'position:fixed; left:0; top:0; width:0; height:0; overflow:hidden; visibility:hidden'
drawer.append(ruler)
const pen = document.createElement('canvas').getContext('2d')
const sizes = new Map()

const LEANS = /(?<![\p{Script=Hiragana}\s]|^)[のとにをはがでへもや]{1,2}(?![\p{Script=Hiragana}\s]|$)|(?<!^)[的与與和之在](?!$)|(?<=\d)[年月日号號時时点點](?!$)/gu

/** The small words between the large ones, set smaller, as sign painters do. */
export function runs(text, loud) {
  if (!loud || [...text].length < 3) return [{ text, small: false }]
  const found = []
  let from = 0
  for (const { 0: said, index } of text.matchAll(LEANS)) {
    if (index > from) found.push({ text: text.slice(from, index), small: false })
    found.push({ text: said, small: true })
    from = index + said.length
  }
  return [...found, { text: text.slice(from), small: false }]
}

export const SMALL = 0.66

/** A narrow space, which few faces have. */
const THIN = 0.17

/** The white between Han or kana and a Latin letter or a digit, from ink to ink, and the least one between a day and its hour, in shares of the size. */
const BESIDE = 0.11, HOUR = 0.28
/** The least white between a letter and the comma after it. */
const CLEAR = 0.07
/** The foot of 月 reaches out to the left, below what one sees as its edge. */
const FOOT = 0.04
const LATIN = /[\p{Script=Latin}\d](?:[\p{Script=Latin}\d.:,/'’–-]*[\p{Script=Latin}\d])?/gu
const heights = new Map()

/** How large Latin letters and digits of another face stand beside the letters of a script, and how much higher, so that both have one middle. */
function beside(stack) {
  const own = ownOf(stack), latin = stack[0]
  if (!own || own === latin || own.whole) return { scale: 1, lift: 0 }
  const key = `${latin.id} ${own.id}`
  if (!heights.has(key)) {
    const ink = (face, letter) => { pen.font = `400 1000px "${family(face.id)}"`; const { actualBoundingBoxAscent: up, actualBoundingBoxDescent: down } = pen.measureText(letter); return [up / 1000, down / 1000] }
    const [up, down] = ink(own, own.scripts.includes('ko') ? '한' : '国'), [cap] = ink(latin, '8')
    const scale = Math.min(1.3, Math.max(0.8, 0.88 * (up + down) / cap))
    heights.set(key, { scale, lift: (up - down - cap * scale) / 2 })
  }
  return heights.get(key)
}

/** A line in the pieces that differ in size: `{ text, scale, lift, gap }`. */
function parts(text, stack, loud) {
  const found = []
  for (const run of runs(text, loud)) {
    const size = run.small ? SMALL : 1
    if (!isTall(text) && !/[\uac00-\ud7af]/.test(text)) { run.text.split(NARROW).forEach((text, n) => found.push({ text, scale: size, lift: 0, gap: n ? THIN : 0 })); continue }
    let from = 0
    const add = (piece, more) => {
      for (const text of piece.split(/(?<=[、。，．：；！？])(?=.)|(?<=[^、。，．])(?=[、。，．])/u)) if (text) {
        // a comma that stands in the middle of its square moves up to the word it ends
        const loose = found.length && /^[、。，．]/.test(text) ? Math.max(0, edge(text[0], 1, true, stack).white - 0.12) : 0
        const mark = [...(found.at(-1)?.text ?? '')].at(-1)
        found.push({ text, scale: size, lift: 0, gap: 0, open: /[、。，．]/.test(mark) || /[！？]/.test(mark) && /^[」』》）”’]/.test(text) ? Math.max(0, edge(mark, 1, false, stack).white - Math.max(0.2, edge(mark, 1, true, stack).white)) : loose, ...more })
      }
    }
    for (const { 0: said, index } of run.text.matchAll(LATIN)) {
      add(run.text.slice(from, index))
      const { scale, lift } = beside(stack)
      add(said, { scale: scale * size, lift: lift * size, latin: true })
      from = index + said.length
    }
    add(run.text.slice(from))
  }
  const touches = /[\u3040-\u30fa\u30fc-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]/
  found.forEach((part, n) => {
    if (part.open) part.gap = -part.open
    const before = found[n - 1]
    if (before && !before.latin && /^[、。，．]/.test(part.text) && touches.test([...before.text].at(-1))) {
      const free = edge([...before.text].at(-1), before.scale, false, stack).white + edge(part.text[0], part.scale, true, stack).white + part.gap
      part.gap += Math.max(0, CLEAR - free)
    }
    if (before && Boolean(before.latin) !== Boolean(part.latin) && touches.test(part.latin ? [...before.text].at(-1) : [...part.text][0])) part.gap = stack.at(-1).scripts.includes('ko') ? 0 : apart(before, part, stack)
    else if (before && part.latin && /[日号號] $/.test(before.text)) part.gap = Math.max(0, HOUR * part.scale - spaceOf(stack))
  })
  return found
}

/** What is missing between two pieces until their ink stands `BESIDE` from each other. */
function apart(one, other, stack) {
  const [before, after] = [[...one.text].at(-1), [...other.text][0]]
  return Math.max(0, BESIDE * Math.min(1, one.scale, other.scale) - edge(before, one.scale, false, stack).white - edge(after, other.scale, true, stack).white - (after === '月' ? FOOT * other.scale : 0))
}
const spaceOf = stack => { pen.font = `400 1000px ${css(stack)}`; return pen.measureText(' ').width / 1000 }

/** The face for Han, kana or Hangul among those of a line. */
const ownOf = stack => stack.find(face => !face.scripts.includes('latin') && !face.scripts.includes('figures'))

const airs = new Map()

/** How much closer letters that fill a square are set than their typeface stands them. Some leave a third of a letter between two, and a title falls apart; in a column that goes for Hangul too. */
function closer(stack, way) {
  const own = ownOf(stack), korean = own?.scripts.includes('ko'), key = `${css(stack)} ${way}`
  if (!own || korean && way !== 'down') return 0
  if (!airs.has(key)) {
    pen.font = `400 1000px ${css(stack)}`
    const gaps = [...korean ? '한밤빵' : '永夜海'].map(letter => {
      const ink = pen.measureText(letter)
      if (way !== 'down') return (ink.width - ink.actualBoundingBoxRight - ink.actualBoundingBoxLeft) / 1000
      drawnBy(stack, way)
      ruler.textContent = letter
      return (ruler.offsetHeight - ink.actualBoundingBoxAscent - ink.actualBoundingBoxDescent) / 1000
    })
    const gap = gaps.reduce((sum, one) => sum + one, 0) / gaps.length
    airs.set(key, gap > 0.14 ? 0.09 - gap : 0)
  }
  return airs.get(key)
}

function drawnBy(stack, way) {
  if (!drawer.isConnected) document.body.append(drawer)
  Object.assign(ruler.style, { fontFamily: css(stack), fontWeight: weightOf(stack), writingMode: way === 'down' ? 'vertical-rl' : 'horizontal-tb', fontFeatureSettings: way === 'down' ? FEATURES.down : FEATURES.across })
}

/** One figure or two side by side stand upright in a column, more of them lie down. */
const UPRIGHT = /(?<![\dA-Za-z.])\d{1,2}(?![\dA-Za-z.])|[，、。．]/g

/** Letters in a size of their own; `air` is taken off both sides of each. */
function piece(content, scale, air) {
  const span = document.createElement('span')
  if (scale !== 1) span.style.fontSize = `${scale}em`
  if (air) Object.assign(span.style, { letterSpacing: `${air}em`, wordSpacing: `${0.12 - air}em`, marginInline: `${air / 2}em ${-air / 2}em` })
  span.append(...content)
  return span
}

/** A comma or a full stop in a column: half as high as a letter and at its upper right, or in the middle as in Traditional Chinese. Many typefaces only know its place in a line. */
function stop(letter, stack) {
  const span = document.createElement('span'), inside = document.createElement('span')
  pen.font = `400 1000px ${css(stack)}`
  const ink = pen.measureText(letter), left = -ink.actualBoundingBoxLeft / 1000, right = ink.actualBoundingBoxRight / 1000, up = ink.actualBoundingBoxAscent / 1000, down = ink.actualBoundingBoxDescent / 1000
  const middle = ownOf(stack)?.scripts.includes('hant'), baseline = (1 + (ink.fontBoundingBoxAscent - ink.fontBoundingBoxDescent) / 1000) / 2
  const x = middle ? 0.5 - (left + right) / 2 : 0.87 - right, y = (middle ? 0.25 - (down - up) / 2 : 0.06 + up) - baseline
  span.style.cssText = 'display:inline-block; position:relative; writing-mode:horizontal-tb; width:1em; height:0.5em; line-height:1; letter-spacing:0'
  inside.style.cssText = `position:absolute; left:${x}em; top:${y}em; white-space:pre`
  inside.textContent = letter
  span.append(inside)
  return span
}

/** Two figures side by side. text-combine-upright sets a pair with a narrow 1 beside the middle of the column. */
function abreast(figures) {
  const span = document.createElement('span'), size = figures.length > 1 ? 0.88 : 1
  span.style.cssText = `display:inline-flex; justify-content:center; align-items:center; writing-mode:horizontal-tb; font-size:${size}em; width:${1 / size}em; height:${1 / size}em; line-height:1; letter-spacing:0`
  span.textContent = figures
  return span
}

export function fillRow(row, text, loud, way = 'across', stack = []) {
  const air = stack.length ? closer(stack, way) : 0
  if (way === 'down') return row.replaceChildren(...runs(text, loud).map(({ text, small }) => {
    let from = 0
    const inside = []
    for (const pair of text.matchAll(UPRIGHT)) {
      inside.push(text.slice(from, pair.index), /\d/.test(pair[0]) ? abreast(pair[0]) : stop(pair[0], stack))
      from = pair.index + pair[0].length
    }
    return piece([...inside, text.slice(from)], small ? SMALL : 1, air)
  }))
  row.replaceChildren(...parts(text, stack, loud).map(({ text, scale, lift, gap, latin }) => {
    const close = latin || !isTall(text) ? 0 : air
    if (scale === 1 && !lift && !gap && !close) return document.createTextNode(text)
    const span = piece([text], 1, close)
    // a span in its own size would pull at the line; its box is taken out of the count and its place told by hand
    span.style.cssText += `;font-size:${scale}em; line-height:0; position:relative; top:${-lift / scale}em; margin-inline-start:${gap / scale + close / 2}em`
    return span
  }))
}

function inkOf(text) {
  const ink = pen.measureText(text)
  return { up: ink.actualBoundingBoxAscent / 1000, down: ink.actualBoundingBoxDescent / 1000, rise: ink.fontBoundingBoxAscent / 1000, fall: ink.fontBoundingBoxDescent / 1000 }
}

const HANGS = /[“”‘’"'«»「」『』,.，。、．]/

/** The white between the box of a line and its ink at one end, and how far the line may hang over its edge there: small lines hang their quotation marks, commas and dots outside. */
function edge(letter, scale, first, stack) {
  if (!letter?.trim()) return { white: 0, hang: 0 }
  pen.font = `400 1000px ${css(stack)}`
  const ink = pen.measureText(letter), white = (first ? -ink.actualBoundingBoxLeft : ink.width - ink.actualBoundingBoxRight) / 1000
  // 日 and its like are narrow in their squares
  const most = /\p{Script=Han}/u.test(letter) ? 0.2 : 0.12
  if (/[\p{L}\p{N}]/u.test(letter)) return { white: (Math.min(most, Math.max(-0.12, white)) + (isTall(letter) ? closer(stack, 'across') / 2 : 0)) * scale, hang: 0 }
  drawnBy(stack, 'across')
  ruler.textContent = letter
  const wide = ruler.offsetWidth / 1000, trimmed = Math.max(0, ink.width / 1000 - wide)
  return { white: Math.max(0, white - trimmed) * scale, hang: HANGS.test(letter) ? wide * scale : 0 }
}

/** Width and the ink around the baseline, for letters of size 1. `before` and `after` are the white at its ends, `girth` is how wide the letters of a column are. */
export function measure(text, stack, way = 'across', loud = false) {
  const name = css(stack)
  const key = `${name}|${way}|${loud}|${text}`
  if (sizes.has(key)) return sizes.get(key)
  closer(stack, way)
  if (way !== 'down') parts(text, stack, loud)
  drawnBy(stack, way)
  fillRow(ruler, text, loud, way, stack)
  const box = ruler.getBoundingClientRect()
  const zoom = ruler.offsetHeight ? (way === 'down' ? box.width / ruler.offsetWidth : box.height / ruler.offsetHeight) || 1 : 1
  const pieces = way === 'down' ? [{ text, scale: 1, lift: 0 }] : parts(text, stack, loud)
  pen.font = `400 1000px ${name}`
  const ink = pieces.map(({ text, scale, lift }) => ({ ...inkOf(text), scale, lift }))
  const long = (way === 'down' ? box.height : box.width) / zoom / 1000, letters = [...text], whole = inkOf(text)
  const girth = way === 'down' ? Math.max(...letters.map(letter => { const { actualBoundingBoxLeft: left, actualBoundingBoxRight: right } = pen.measureText(letter); return (left + right) / 1000 })) : 1
  const [first, last] = way === 'down' ? [{ white: isTall(letters[0]) ? Math.min(0.12, Math.max(0, 0.88 + closer(stack, way) / 2 - inkOf(letters[0]).up)) : 0, hang: 0 }, { white: 0, hang: 0 }] : [edge(letters[0], ink[0].scale, true, stack), edge(letters.at(-1), ink.at(-1).scale, false, stack)]
  const said = {
    long, up: Math.max(...ink.map(({ up, scale, lift }) => up * scale + lift)), down: Math.max(0, ...ink.map(({ down, scale, lift }) => down * scale - lift)),
    before: first.white, after: last.white, hang: [first.hang, last.hang], rise: whole.rise, fall: whole.fall, girth
  }
  sizes.set(key, said)
  return said
}

/** How far apart the baselines of two Latin lines that begin at one edge must be for no tail of the first to touch a letter below it. */
export function clearing(one, other, stack) {
  pen.font = `400 1000px ${css(stack)}`
  const placed = text => [...text].map((letter, n) => {
    const from = pen.measureText(text.slice(0, n)).width / 1000, ink = pen.measureText(letter)
    return { ...inkOf(letter), left: from - ink.actualBoundingBoxLeft / 1000, right: from + ink.actualBoundingBoxRight / 1000 }
  }).filter(({ left, right }) => right > left)
  const under = placed(other)
  return Math.max(0, ...placed(one).filter(({ down }) => down > 0.05).flatMap(tail => under.filter(({ left, right }) => left < tail.right + AIR && right > tail.left - AIR).map(({ up }) => tail.down + up + AIR)))
}
const AIR = 0.05

/** Capitals and figures reach this high; what hangs below does not count when lines are stacked. */
export const capOf = stack => measure('H8', stack).up

export { FEATURES }
