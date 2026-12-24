export const ROLES = ['title', 'line', 'when', 'where', 'by']

const NAMED = new RegExp(`^(${ROLES.join('|')})\\s*[:：]\\s*(.*)$`, 'i')
const WHEN = /\d{1,2}[:：.h]\d{2}|\d{1,4}\s*[./年月-]\s*\d{1,2}|\d{1,2}\s*(am|pm|uhr|h\b|[点點時时시월])|[周週][一二三四五六日天末]|星期|[月火水木金土日]曜|요일|今晚|明晚|今夜|\b(mon|tues|wednes|thurs|fri|satur|sun)day|\b(mon|diens|donners|frei|sams|sonn)tag|mittwoch|\b(lun|mar|mercre|jeu|vendre|same)di\b|dimanche|\b(lunes|martes|miércoles|jueves|viernes|sábado|domingo)\b|\b(january|february|april|june|july|august|september|october|november|december|januar|februar|märz|juni|juli|oktober|dezember)\b/i
const BY = /^(by|with|von|mit|par|avec|por|con|[绘繪畫画文作演]|主[办辦催演]|作者|絵|出演|글|그림|연주|주최)[\s:：　]/i

/** What stands on the poster. Either `title: …` lines, or lines as a person writes them: the first is the largest. */
export function read(text) {
  const words = Object.fromEntries(ROLES.map(role => [role, '']))
  const add = (role, said) => { words[role] = words[role] ? `${words[role]}\n${said}` : said }
  let lines = text.normalize('NFC').split(/\n|\\n/).map(line => line.trim()).filter(Boolean)
  if (lines.some(line => NAMED.test(line))) {
    let role = 'title'
    for (const line of lines) {
      const named = NAMED.exec(line)
      if (named) role = named[1].toLowerCase()
      const said = named ? named[2] : line
      if (said) add(role, said)
    }
    return words
  }
  if (lines.length === 1) lines = lines[0].split(/\s*[,，、;；|｜·]\s*(?=\D|\d{1,2}[.:]|\d+[月年])/).filter(Boolean)
  const [title = '', ...others] = lines
  words.title = title
  const rest = []
  for (const line of others) WHEN.test(line) ? add('when', line) : BY.test(line) ? add('by', line) : rest.push(line)
  const place = rest.length > 1 || words.when ? rest.pop() : ''
  if (place) words.where = place
  for (const line of rest) add('line', line)
  return words
}

export const written = words => ROLES.filter(role => words[role]).flatMap(role => words[role].split('\n').map((line, place) => place ? line : `${role}: ${line}`)).join('\n')

const CJK = /[\u3000-\u30ff\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]/
export const isTall = text => CJK.test(text)

/** Characters a script's own national standard holds; only the browser's old decoders know them. */
const holds = (label, [from, to], trails) => {
  const known = new Set()
  const decoder = new TextDecoder(label)
  for (let lead = from; lead <= to; lead++) for (const [low, high] of trails) for (let trail = low; trail <= high; trail++) known.add(decoder.decode(new Uint8Array([lead, trail])))
  return known
}
let simplified, traditional

export function scriptOf(text, language = '') {
  if (/[\uac00-\ud7af\u3130-\u318f]/.test(text)) return 'ko'
  if (/[\u3041-\u30ff]/.test(text)) return 'ja'
  if (!/[\u3400-\u9fff]/.test(text)) return isTall(text) ? { ja: 'ja', 'zh-Hant': 'hant' }[language] ?? 'hans' : 'latin'
  simplified ??= holds('gbk', [0xb0, 0xf7], [[0xa1, 0xfe]])
  traditional ??= holds('big5', [0xa4, 0xf9], [[0x40, 0x7e], [0xa1, 0xfe]])
  let score = 0
  for (const letter of text) score += simplified.has(letter) - traditional.has(letter)
  if (score) return language === 'ja' ? 'ja' : score > 0 ? 'hans' : 'hant'
  return { ja: 'ja', 'zh-Hant': 'hant', 'zh-Hans': 'hans' }[language] ?? 'hans'
}

const LANGUAGE = { hans: 'zh-Hans', hant: 'zh-Hant', ja: 'ja', ko: 'ko', latin: 'en' }
const OPENING = /^[（《「『【〈〔“‘([¿¡]+$/
const JOINS_PREVIOUS = /^(?:[のとにをはがでへもやかなよねらただて的了着地们們吗嗎呢吧啊]|[^\p{L}\p{N}])+$/u
const UNITS = /^[年月日号號時时点點分회시분월일]/

/** Pieces a line may break between: words, with the punctuation and the particles that lean on them. */
export function pieces(text, script) {
  if (script === 'ko') return text.split(/(?<=\s)(?=\S)/)
  if (script === 'latin') return text.split(/(?<=[ \t])(?=\S)/).reduceRight((found, word) => LEANS_ON.test(word) && found.length ? [word + found[0], ...found.slice(1)] : [word, ...found], [])
  const found = []
  let glue = false
  for (const { segment } of new Intl.Segmenter(LANGUAGE[script], { granularity: 'word' }).segment(text)) {
    const before = found.at(-1) ?? ''
    const joins = glue || !segment.trim() || JOINS_PREVIOUS.test(segment) && !OPENING.test(segment) || (UNITS.test(segment) || [...segment].length === 1) && /\d$/.test(before) || /^\d/.test(segment) && /[年月]$/.test(before)
    if (found.length && joins) found[found.length - 1] += segment
    else found.push(segment)
    glue = OPENING.test(segment)
  }
  return found
}

/** Small words of the languages written in Latin letters. They stay on the line of the word they lead to, so none is left alone at an end. */
const LEANS_ON = /^[¿¡“„«"']?(?:an?|the|of|at|in|on|to|and|or|for|by|with|from|der|die|das|dem|den|des|ein|eine[mnrs]?|und|von|vom|zu[mr]?|im|am|auf|mit|le|la|les|un|une|du|de|et|en|au|aux|à|dans|sur|pour|el|los|las|una|unos|unas|del|al|y|e|o|con|por|para|il|lo|gli|i|di|da|w|z|ze|na|do|od|po|za|u)\s$/i

/** How a compositor sets what a person typed in Latin letters: a real apostrophe and quotation marks, a dash between two dates, a narrow space before "pm". */
export function dressed(text, script, role = '') {
  if (script !== 'latin') return text
  const german = /[äöüß]/i.test(text)
  let set = text.replace(/(?<=[\p{L}\d])'/gu, '’').replace(/"([^"]*)"/g, german ? '„$1“' : '“$1”').replace(/(\d) (?=(?:am|pm|a\.m\.|p\.m\.|uhr|h)(?![\p{L}]))/giu, `$1${NARROW}`).replace(/(\d\u202fh) (?=\d)/g, `$1${NARROW}`)
  if (role === 'when') set = set.replace(/ -{1,2} /g, ' – ').replace(/(?<![\d-]\d*-?)(\b\d{1,2})-(?=\d{1,2}\b(?!-))/g, '$1–')
  return set
}
export const NARROW = '\u202f'

/** A date and an hour are one thing each: in Latin letters they come apart at the last comma or nowhere, in Asian ones between the day and what follows it. */
export function halves(text, script) {
  if (script !== 'latin') return text.split(/(?<=[，、,])|(?<=\s)(?=\S)(?<![年月년월]\s+)|(?<=[日号號])(?=[^\s（(，、,）)])|(?<=[）)])(?=[^\s，、,])/u).reduce((found, part) => found.length && (/^[–—~～（(-]/.test(part) || /[–—~～-]\s*$/.test(found.at(-1))) ? [...found.slice(0, -1), found.at(-1) + part] : [...found, part], [])
  const at = text.lastIndexOf(', ')
  return at < 0 ? [text] : [text.slice(0, at + 2), text.slice(at + 2)]
}

/** Small words that belong to what follows. */
const LEFT_BEHIND = /(?:^|\s)(?:an?|the|of|at|in|on|to|and|or|for|by|with|der|die|das|und|le|la|les|de|et|el|los|y)$/i

/** Break into this many lines so that they come out even, and rather after a comma than elsewhere. */
export function broken(parts, count, width) {
  const n = parts.length
  if (count >= n) return parts.map(part => part.trim())
  const line = (from, to) => parts.slice(from, to).join('').trim()
  const rough = (width(line(0, n)) / count) ** 3 * 0.5
  const lonely = (said, last) => isTall(said) && [...said].length <= (last && [...line(0, n)].length > 7 ? 2 : 1) && count < [...line(0, n)].length ? rough * 3 : LEFT_BEHIND.test(said) && !last ? rough * 0.8 : 0
  const best = Array.from({ length: count + 1 }, () => Array(n + 1).fill([Infinity, 0]))
  best[0][0] = [0, 0]
  for (let row = 1; row <= count; row++)
    for (let end = row; end <= n; end++)
      for (let start = row - 1; start < end; start++) {
        const cost = best[row - 1][start][0] + width(line(start, end)) ** 3 + lonely(line(start, end), end === n) + (end === n || /[，。、！？：；,.!?…]\s*$/.test(parts[end - 1]) ? 0 : rough)
        if (cost < best[row][end][0]) best[row][end] = [cost, start]
      }
  const lines = []
  for (let row = count, end = n; row > 0; row--) {
    lines.unshift(line(best[row][end][1], end))
    end = best[row][end][1]
  }
  return lines
}
