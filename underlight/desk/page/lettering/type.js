import { scriptOf } from './words.js'

/** Faces are given by the server: `{ id, voice, scripts, url, weight }`. A voice speaks several scripts; Latin letters and figures always come from its Latin face. */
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

export const family = id => `letters-${id}`

/** Latin first: the figures of a Chinese face are rarely as good as those of its Latin neighbour. */
export function stackOf(voice, script) {
  const plain = plainOf(voice), latin = faceFor(voice, 'latin') ?? faceFor(plain, 'latin')
  const own = script === 'latin' ? null : faceFor(voice, script) ?? faceFor(plain, script)
  return [latin, own].filter(Boolean)
}

export const css = stack => stack.map(face => `"${family(face.id)}"`).join(', ')

/** Every face is announced for all weights, so this only moves the axis of a variable one and nothing is thickened. */
export const weightOf = stack => stack[0]?.weight || 400

export function load(face) {
  if (!loading.has(face.id)) {
    const font = new FontFace(family(face.id), face.names ? face.names.map(name => `local("${name}")`).join(', ') : `url("${face.url}")`, { weight: '1 1000' })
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

const FEATURES = '"palt", "kern"'
const ruler = document.createElement('div')
ruler.style.cssText = `position:absolute; visibility:hidden; white-space:pre; font-size:1000px; line-height:1; width:max-content; contain:layout style; font-feature-settings:${FEATURES}`
// letters this large would make the page around them scroll
const drawer = document.createElement('div')
drawer.style.cssText = 'position:fixed; left:0; top:0; width:0; height:0; overflow:hidden; visibility:hidden'
drawer.append(ruler)
const pen = document.createElement('canvas').getContext('2d')
const sizes = new Map()

const LEANS = /^(?:[のとにをはがでへもや的与與和之在]|[年月日号號時时点點])$/

/** The small words between the large ones, set smaller, as sign painters do. */
export function runs(text, loud) {
  if (!loud) return [{ text, small: false }]
  const found = []
  const letters = [...text]
  letters.forEach((letter, place) => {
    const small = place > 0 && place < letters.length && LEANS.test(letter) && letters.length > 2 && (!/[年月日号號時时点點]/.test(letter) || /\d/.test(letters[place - 1]))
    if (found.length && found.at(-1).small === small) found.at(-1).text += letter
    else found.push({ text: letter, small })
  })
  return found
}

export const SMALL = 0.66

/** Two figures stand side by side in a column, more of them lie down. */
const PAIR = /(?<![\dA-Za-z.:])\d{2}(?![\dA-Za-z.:])/g

export function fillRow(row, text, loud, way = 'across') {
  if (way === 'down') {
    let from = 0
    const parts = []
    for (const pair of text.matchAll(PAIR)) {
      const span = document.createElement('span')
      span.style.textCombineUpright = 'all'
      span.textContent = pair[0]
      parts.push(text.slice(from, pair.index), span)
      from = pair.index + 2
    }
    return row.replaceChildren(...parts, text.slice(from))
  }
  row.replaceChildren(...runs(text, loud).map(run => {
    if (!run.small) return document.createTextNode(run.text)
    const span = document.createElement('span')
    span.style.fontSize = `${SMALL}em`
    span.textContent = run.text
    return span
  }))
}

/** Width and the ink around the baseline, for letters of size 1. */
export function measure(text, stack, way = 'across', loud = false) {
  const name = css(stack)
  const key = `${name}|${way}|${loud}|${text}`
  if (sizes.has(key)) return sizes.get(key)
  if (!drawer.isConnected) document.body.append(drawer)
  ruler.style.fontFamily = name
  ruler.style.fontWeight = weightOf(stack)
  ruler.style.writingMode = way === 'down' ? 'vertical-rl' : 'horizontal-tb'
  fillRow(ruler, text, loud, way)
  const box = ruler.getBoundingClientRect()
  const zoom = ruler.offsetHeight ? (way === 'down' ? box.width / ruler.offsetWidth : box.height / ruler.offsetHeight) || 1 : 1
  pen.font = `${weightOf(stack)} 1000px ${name}`
  const ink = pen.measureText(text)
  const said = {
    long: (way === 'down' ? box.height : box.width) / zoom / 1000, up: ink.actualBoundingBoxAscent / 1000, down: Math.max(0, ink.actualBoundingBoxDescent) / 1000,
    before: Math.min(0.12, Math.max(-0.12, -ink.actualBoundingBoxLeft / 1000)), rise: ink.fontBoundingBoxAscent / 1000, fall: ink.fontBoundingBoxDescent / 1000
  }
  sizes.set(key, said)
  return said
}

/** Capitals and figures reach this high; what hangs below does not count when lines are stacked. */
export const capOf = stack => measure('H8', stack).up

export { FEATURES }
