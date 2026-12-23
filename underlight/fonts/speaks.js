/** Whose language a line is in, and where a Chinese or Japanese line may break. What somebody wrote is set in one face, whatever the page speaks. */
const signs = (encoding, from, to, trails) => {
  const read = new TextDecoder(encoding), found = new Set()
  for (let lead = from; lead <= to; lead++) for (const trail of trails) {
    const sign = read.decode(new Uint8Array([lead, trail]))
    if (/^\p{sc=Han}$/u.test(sign)) found.add(sign)
  }
  return found
}
const span = (from, to) => Array.from({ length: to - from + 1 }, (_, at) => from + at)
let simple, full, japan

export function languageOf(text, page = document.documentElement.lang || 'en') {
  if (/\p{sc=Hang}/u.test(text)) return 'ko'
  if (/[\p{sc=Hira}\p{sc=Kana}]/u.test(text)) return 'ja'
  if (!/\p{sc=Han}/u.test(text)) return /[a-z]/i.test(text) ? 'en' : page
  simple ??= signs('gbk', 0xB0, 0xF7, span(0xA1, 0xFE))
  full ??= signs('big5', 0xA4, 0xC6, [...span(0x40, 0x7E), ...span(0xA1, 0xFE)])
  if (page === 'ja') {
    japan ??= signs('euc-jp', 0xB0, 0xF4, span(0xA1, 0xFE))
    if ([...text].every(sign => !/\p{sc=Han}/u.test(sign) || japan.has(sign))) return 'ja'
  }
  let less = 0, more = 0
  for (const sign of text) {
    if (simple.has(sign) && !full.has(sign)) less++
    if (full.has(sign) && !simple.has(sign)) more++
  }
  return less > more ? 'zh-Hans' : more > less ? 'zh-Hant' : /^zh/.test(page) ? page : 'zh-Hans'
}

const PHRASES = globalThis.CSS?.supports('word-break', 'auto-phrase'), LAST = 3, SHORT = 6
/** Little words that lean on the one before. Every other word of one letter leans on the next: two are a pair, a count takes its thing along (一句话). */
const BEHIND = /^[的了着著过過们們里裡上下中吗嗎呢吧啊地得者些个個张張种種次遍边邊来來去到出进進好完住成]$/
const cutters = {}

/** The parts of a text between which its line may break, or `null` where the browser knows them by itself. */
export function parts(text, language = languageOf(text)) {
  if (text.length < 5 || !/\p{sc=Han}/u.test(text) || !globalThis.Intl?.Segmenter || !(/^zh/.test(language) || language === 'ja' && !PHRASES)) return null
  cutters[language] ??= new Intl.Segmenter(language, { granularity: 'word' })
  const found = []
  let holds = false
  for (const { segment } of cutters[language].segment(text)) {
    const alone = /^\p{sc=Han}$/u.test(segment) && !BEHIND.test(segment), counted = alone && /^[一两兩几幾每这這那哪]\p{sc=Han}$/u.test(found.at(-1) ?? '')
    if (found.length && (holds || counted || !/[\p{L}\p{N}]/u.test(segment) || BEHIND.test(segment) || /^[\p{sc=Hira}ー]/u.test(segment))) found[found.length - 1] += segment
    else found.push(segment)
    holds = alone && !holds && !counted || /[「『（《“‘(]$/.test(segment)
  }
  // no last line of one or two letters, in a text of a few letters none of one
  const least = text.length > SHORT ? LAST : LAST - 1
  while (found.length > 1 && (found.at(-1).match(/[\p{L}\p{N}]/gu) ?? []).length < least) found.push(found.splice(-2).join(''))
  return found.length > 1 ? found : null
}

/** Puts a text into an element with its places for breaking. The words it holds stay the same. */
export function lay(element, text, language) {
  const found = parts(text, language)
  if (!found) return element.append(text)
  element.style.wordBreak = 'keep-all'
  element.append(...found.flatMap((part, at) => at ? [document.createElement('wbr'), part] : [part]))
}

/** Where a text stands alone, its line may break between words only. A button lays its own parts beside each other, there it stays whole. */
const READ = new Set(['P', 'SPAN', 'H1', 'H2', 'H3', 'B', 'SMALL', 'LI', 'FIGCAPTION', 'LEGEND'])

/** Puts a text into an element of the page: in the face of its own language, and broken between words. For `putWordsWith` of `dom.js`. */
export function put(element, text) {
  const language = element.lang || (/[\p{sc=Han}\p{sc=Hira}\p{sc=Kana}\p{sc=Hang}]/u.test(text) ? languageOf(text) : '')
  if (language && language !== document.documentElement.lang) element.lang = language
  READ.has(element.tagName) ? lay(element, text, language || undefined) : element.append(text)
}

/** A field cannot hold places for breaking. While nobody writes in it, its words are read from a copy that lies over it. Lay `element` beside the field, and call `show()` whenever its words changed. */
export function reading(field) {
  const element = Object.assign(document.createElement('div'), { className: 'read', ariaHidden: 'true' })
  let shown
  return { element, show() {
    const text = field.value || field.placeholder, language = field.lang = languageOf(text), key = [language, text, Boolean(field.value)].join()
    if (key === shown) return
    shown = key
    const lines = text.split('\n')
    element.hidden = !lines.some(line => parts(line, language))
    element.lang = language
    element.classList.toggle('hint', !field.value)
    element.replaceChildren()
    if (!element.hidden) lines.forEach((line, at) => {
      if (at) element.append(document.createElement('br'))
      lay(element, line, language)
    })
  } }
}
