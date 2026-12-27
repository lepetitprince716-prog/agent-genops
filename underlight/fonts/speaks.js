/** Whose language a line is in, and where a Chinese or Japanese line may break. What somebody wrote is set in one face, whatever the page speaks. */
const signs = (encoding, from, to, trails) => {
  // a line break behind each pair, so that one without a sign takes nothing of the next
  const pairs = span(from, to).flatMap(lead => trails.flatMap(trail => [lead, trail, 10]))
  return new Set(new TextDecoder(encoding).decode(new Uint8Array(pairs)).match(/^\p{sc=Han}$/gmu))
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
/** Words of a desk that the browser's list of words does not know. */
const OURS = /(显示卡|顯示卡|显卡|顯卡|显存|顯存|画桌|畫桌|画风|畫風|像素|底模|账号|帳號|端口|金钥|金鑰|载入|載入|套件|上色|原图|原圖|小图|小圖|动图|動圖|动静|動靜|出现(?=在)|出現(?=在)|速度|接着|接著|[一小]会儿|[一小]會兒|细钢笔|細鋼筆|分钟|分鐘|大模型|工作流|图层|圖層|等粗线|等粗線)/
/** What leans on the word behind it, as far as both stay short together: 没能|下载, 都不|行, 一|处. */
const LEANS = /[没沒不都就也还還再先会會能把被给給这這那哪每第一两兩几幾]$/, TOGETHER = 5
/** A number and what it counts are one, `(가)` stays with what it follows, and a name of a file may break behind a dash before it breaks in a word. */
const TIED = /(\d[\d.,]*\s?×\s?\d[\d.,]*(?:\s?[a-z]{1,4}(?![a-z]))?|(?:[第约約]\s?)?\d[\d.,:]*[\s\u2009]?(?:[a-zà-ÿ°%]{1,9}(?![a-zà-ÿ])|[\p{sc=Kana}ー]+|\p{sc=Hang}{1,3}|\p{sc=Han}{1,2})|[이가을를은는]\([이가을를은는]\)|[\w-]{9,}\.[a-z]\w{2,11})/iu
const cutters = {}
const words = (text, language) => {
  cutters[language] ??= new Intl.Segmenter(language, { granularity: 'word' })
  return text.split(OURS).flatMap((piece, at) => at % 2 ? [piece] : [...cutters[language].segment(piece)].map(({ segment }) => segment))
}

/** The parts of a text between which its line may break, or `null` where the browser knows them by itself. */
export function parts(text, language = languageOf(text)) {
  if (text.length < 5 || !/\p{sc=Han}/u.test(text) || !globalThis.Intl?.Segmenter || !(/^zh/.test(language) || language === 'ja' && !PHRASES)) return null
  const found = []
  let holds = false
  for (const segment of words(text, language)) {
    const last = found.at(-1) ?? '', leans = /[第约約]\s?$/.test(last) && /^\d/.test(segment) || /^\p{L}/u.test(segment) && (/\d\s?$/.test(last) && segment.length < 4 || LEANS.test(last) && last.length + segment.length <= TOGETHER)
    const alone = /^\p{sc=Han}$/u.test(segment) && !BEHIND.test(segment), counted = alone && /^[一两兩几幾每这這那哪]\p{sc=Han}$/u.test(last)
    if (found.length && (holds || counted || leans || !/[\p{L}\p{N}]/u.test(segment) || BEHIND.test(segment) || /^[\p{sc=Hira}ー]/u.test(segment))) found[found.length - 1] += segment
    else found.push(segment)
    holds = alone && !holds && !counted || /[「『（《“‘(]$/.test(segment)
  }
  // no last line of one or two letters, in a text of a few letters none of one
  const least = text.length > SHORT ? LAST : LAST - 1
  while (found.length > 1 && (found.at(-1).match(/[\p{L}\p{N}]/gu) ?? []).length < least) found.push(found.splice(-2).join(''))
  return found.length > 1 ? found : null
}

const make = (tag, ...inside) => { const element = document.createElement(tag); element.append(...inside); return element }
const tied = text => text.split(TIED).flatMap((piece, at) => {
  if (at % 2 === 0) return piece ? [piece] : []
  const pieces = /\.[a-z]\w+$/i.test(piece) ? piece.split(/(?<=[_-])/) : [piece]
  return pieces.flatMap((one, at) => [...at ? [make('wbr')] : [], one.length < 24 ? make('nobr', one) : one])
})

/** Puts a text into an element with its places for breaking. The words it holds stay the same. */
export function lay(element, text, language) {
  const found = parts(text, language)
  if (found) element.style.wordBreak = 'keep-all'
  element.append(...(found ?? [text]).flatMap((part, at) => at ? [make('wbr'), ...tied(part)] : tied(part)))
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
  const element = Object.assign(document.createElement('div'), { className: 'ul-read', ariaHidden: 'true' })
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
