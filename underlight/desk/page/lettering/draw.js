import { FEATURES, css, fillRow, measure, stackOf, weightOf } from './type.js'
import { scriptOf } from './words.js'

const px = value => `${Math.round(value * 1000) / 1000}px`

/** Lays the letters of a composition into `place`, a box as large as its canvas in CSS pixels. The page, the print and the picture all come through here. */
export function show(place, composition, language = '') {
  const script = scriptOf(composition.blocks.map(block => block.words).join(''), language)
  place.style.cssText += `;position:relative; width:${px(composition.canvas[0])}; height:${px(composition.canvas[1])}; font-feature-settings:${FEATURES}; font-synthesis:none; font-kerning:normal; line-height:1`
  place.replaceChildren(...composition.blocks.map((block, number) => {
    const holder = document.createElement('div')
    holder.className = 'letters'
    holder.dataset.number = number
    if (block.behind) holder.dataset.behind = ''
    holder.style.cssText = `position:absolute; inset:0; color:${block.ink}; pointer-events:none`
    const stack = stackOf(block.voice, script)
    holder.style.fontFamily = css(stack)
    holder.style.fontWeight = weightOf(stack)
    holder.append(...block.rows.map(row => {
      const line = document.createElement('span')
      const { rise, fall } = measure(row.text, stack, block.way === 'down' ? 'down' : 'across', block.loud)
      line.style.cssText = `position:absolute; white-space:pre; pointer-events:auto; font-size:${px(row.size)}; line-height:${px(row.size)}`
      fillRow(line, row.text, block.loud, block.way)
      const drop = (1 - rise - fall) / 2 + rise
      if (block.way === 'down') line.style.cssText += `;writing-mode:vertical-rl; left:${px(row.x - row.size / 2)}; top:${px(row.y)}`
      else if (block.way === 'up') line.style.cssText += `;left:${px(row.x)}; top:${px(row.y - drop * row.size)}; transform-origin:0 ${px(drop * row.size)}; transform:rotate(-90deg)`
      else line.style.cssText += `;left:${px(row.x)}; top:${px(row.y - drop * row.size)}`
      return line
    }))
    return holder
  }))
}
