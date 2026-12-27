const SQUARE = '\\u3040-\\u30ff\\u3400-\\u9fff\\uac00-\\ud7af'
/** A name in letters that stand in words is a word of its own, but a Korean or Japanese ending may follow it. The same rule stands in `cast/people.py`. */
const LETTER = `(?![${SQUARE}])[\\p{L}\\p{M}]`
export const spelled = name => {
  const alone = new RegExp(LETTER, 'u').test(name)
  return new RegExp(`${alone ? `(?<!${LETTER})` : ''}${name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}${alone ? `(?!${LETTER})` : ''}`, 'iu')
}
