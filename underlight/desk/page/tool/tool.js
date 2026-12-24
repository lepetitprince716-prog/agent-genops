import { h } from '../dom.js'
import { act } from '../sign.js'
import { penned } from '../pens.js'
import { languageOf, reading } from '/underlight/fonts/speaks.js'

const css = new URL('tool.css', import.meta.url).href

/** The first line of a tool: the name of its card as it stands on the envelope, and the one way out. What stands between them belongs to the tool. */
export const heading = (name, away, say, ...between) => h('div', { class: 'top' }, h('h2', {}, name), h('div', { class: 'acts' }, ...between, act('back', say('desk.never_mind'), { class: 'away', onclick: away })))

/** One of several. A ring lies round what is chosen, and its name on yellow once the person chose it. */
export const choice = (words, { chosen = false, yours = false, ...given }, ...before) => h('button', { type: 'button', 'data-pen': 'ring', 'aria-pressed': String(chosen), ...given, class: `opt ${yours ? 'yours' : ''} ${given.class ?? ''}`.replace(/ +/g, ' ').trim() }, ...before, ...Array.isArray(words) ? words : [h('span', {}, words)])

/** A tool with a root of its own takes the look in with this link, and its rings with `penned`. */
export const look = `<link rel="stylesheet" href="/underlight/fonts/roles.css"><link rel="stylesheet" href="${css}">`
/** `act` is every button that is not the main one: a sign and its words, on no ground of its own. */
export { act, penned }

const heard = (field, show) => {
  const value = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(field), 'value')
  Object.defineProperty(field, 'value', { configurable: true, get: () => value.get.call(field), set: words => { value.set.call(field, words); show() } })
  field.addEventListener('input', show)
  show()
  return field
}
/** A field in which a person writes: in the hand of the language they write, and broken between words while nobody writes. Call it once its hint stands and it lies in its slip. */
export function written(field) {
  const read = reading(field)
  field.after(read.element)
  return heard(field, read.show)
}
/** The same for fields that share a slip, without the breaking. */
export const inTheirHand = field => heard(field, () => { field.lang = languageOf(field.value || field.placeholder) })

/** On a sheet that holds the picture too, `others` take the height they need and the picture the rest. The page works with `--tool`. What a style lays beside the picture says `--beside` there and takes none. */
export function fits(host, ...others) {
  let last = 0
  const measure = () => {
    const sheet = host.closest('.with-tool'), high = others.reduce((sum, one) => sum + (one.offsetHeight && !getComputedStyle(one).getPropertyValue('--beside') && one.offsetHeight + parseFloat(getComputedStyle(one).marginTop)), 0)
    if (!sheet || Math.abs(high - last) < 3) return
    last = high
    sheet.style.setProperty('--tool', `${Math.ceil(high)}px`)
  }
  const sized = new ResizeObserver(measure)
  others.forEach(one => sized.observe(one))
}

/** Words longer than their slip show how they begin as soon as nobody writes in them. */
addEventListener('focusout', event => {
  const [left] = event.composedPath()
  if (left.matches?.('.slip textarea')) left.scrollTop = 0
})
