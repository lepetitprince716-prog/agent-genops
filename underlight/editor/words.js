import { reading } from '/underlight/fonts/speaks.js'
import { sizeOf } from '/underlight/fonts/type.js'
import { say } from './hub.js'
import { h, sign } from './signs.js'
import { heed, look, said, step, useOlder, writeIdea, writePrompt } from './said.js'
import { own } from './own.js'
import { layAgain, sizing } from './place.js'
import { note } from './slip.js'
import { widget } from './sheet.js'
import { sheets, standing } from './table.js'
import { changedWords } from './yellow.js'

/** The largest step at which the words have room, with how many lines they may take. */
const FRESH = ['hint-wide', 'hint-low', 'hint-narrow', 'sentence-wide'], WRITTEN = { 'sentence-wide': 3, 'sentence-low': 4, line: 6 }, LINES = 6, OPEN = 260, AROUND = 48

export const slipField = h('textarea', { spellcheck: false, rows: 1 })
const read = reading(slipField)
const prompt = h('textarea', { spellcheck: false, rows: 1, lang: 'en' })
const under = h('div', { className: 'ul-under', ariaHidden: true })
const old = h('p', { lang: 'en' })
const use = h('button', { type: 'button', className: 'ul-act', onclick: useOlder })
const its = {
  slip: h('div', { className: 'ul-slip' }, slipField, read.element),
  prompt: h('div', { className: 'ul-prompt' }, under, prompt),
  old: h('div', { className: 'ul-old' }, old, use),
}
export const words = h('div', { className: 'ul-hand ul-words' }, its.slip, note, its.prompt, its.old)

slipField.addEventListener('input', () => writeIdea(slipField.value))
prompt.addEventListener('input', () => writePrompt(prompt.value))
prompt.addEventListener('scroll', () => { under.scrollTop = prompt.scrollTop })
for (const field of [slipField, prompt]) field.addEventListener('change', step)
prompt.addEventListener('blur', () => show(said()))

/** ComfyUI moves sheets, deletes them and runs on keys. While somebody writes, all of that belongs to the text. */
export function shield(element) {
  for (const event of ['keydown', 'keyup', 'keypress', 'copy', 'cut', 'paste', 'pointerdown', 'pointermove', 'pointerup', 'mousedown', 'dblclick', 'contextmenu']) {
    element.addEventListener(event, told => { if (!(told.key === 'Enter' && (told.ctrlKey || told.metaKey)) && told.button !== 1) told.stopPropagation() })
  }
  element.addEventListener('wheel', told => {
    const field = told.target.closest('textarea, .ul-old p')
    if (field && field.scrollHeight > field.clientHeight + 1 && !told.ctrlKey) told.stopPropagation()
  })
}
shield(words)

/** Broken between words the same sentence may take a line more. */
const tall = () => Math.max(slipField.scrollHeight, read.element.scrollHeight)
const both = style => { for (const one of [slipField, read.element]) Object.assign(one.style, style) }

/** A blank slip is as large as the sheet lets it be, a written one as high as its words. Alone on its sheet it may go on to the foot of it. */
function fit(fresh) {
  both({ height: fresh ? '100%' : '0' })
  const room = fresh ? slipField.clientHeight : 0
  let most
  for (const role of fresh ? FRESH : Object.keys(WRITTEN)) {
    const [size, line] = sizeOf(role)
    both({ fontSize: `${size}px`, lineHeight: `${line}px` })
    most = Math.max(LINES * line, its.prompt.hidden && its.old.hidden ? words.clientHeight - note.offsetHeight - AROUND : 0)
    if (tall() <= (fresh ? room : WRITTEN[role] * line) + 1) break
  }
  if (!fresh) both({ height: `${Math.min(tall(), most)}px` })
  its.slip.classList.toggle('ul-more', tall() > slipField.clientHeight + 2)
}

/** A card that draws from nothing but words asks for a picture in a whole sentence, every other one for what it needs. */
export const asked = label => label && label !== say('card.text_to_picture.words') ? label : say('editor.write_here')

function fill(field, text) {
  if (field.value !== text) field.value = text
}

sizing.add(sheet => sheet.contains(slipField) && fit(its.slip.classList.contains('ul-fresh')))

let needed = 0, showed = ''
/** A turned value says nothing new of the words, and asking for their height at every move costs more than all the rest. */
const heard = now => {
  const says = now && JSON.stringify([now.mark.sheet, now.mark.version, now.prompt, now.idea, now.older, now.by, now.wrote, now.mark.shown])
  if (says === showed) return
  showed = says
  show(now)
}
function show(now) {
  if (!now) return
  const { mark, idea, older, by } = now
  const open = !older && now.prompt.trim() !== '' && (Boolean(by) || (mark.shown && now.prompt !== idea.trim()) || Boolean(now.wrote))
  const fresh = !open && !older && !mark.shown
  fill(slipField, idea)
  slipField.placeholder = asked((widget('prompt') ?? widget('words'))?.widget.label)
  slipField.ariaLabel = say('editor.idea')
  read.show()
  its.slip.classList.toggle('ul-fresh', fresh)
  its.prompt.hidden = !open
  its.old.hidden = !older
  if (older) {
    old.textContent = older.prompt
    use.replaceChildren(sign('again'), say('editor.use_older'))
  }
  if (open) {
    fill(prompt, now.prompt)
    prompt.ariaLabel = say('editor.prompt')
    under.replaceChildren(...changedWords(now.wrote || now.prompt, now.prompt).map(([text, changed]) => changed ? h('mark', {}, text) : text), '\n')
  }
  fit(fresh)
  if (open) {
    prompt.style.height = '0'
    prompt.style.height = `${prompt.scrollHeight}px`
    its.prompt.classList.toggle('ul-one-layer', under.scrollHeight !== prompt.scrollHeight)
    const long = prompt.scrollHeight > its.prompt.clientHeight + 2
    its.prompt.classList.toggle('ul-long', long)
    its.prompt.style.setProperty('--ul-whole', `${prompt.scrollHeight}px`)
    its.prompt.style.setProperty('--ul-open', `${Math.min(prompt.scrollHeight, OPEN)}px`)
  }
  const high = note.offsetHeight + (fresh ? 0 : tall() + (open ? prompt.scrollHeight : 0) + (older ? old.scrollHeight + 38 : 0))
  if (high === needed || (its.prompt.classList.contains('ul-long') && document.activeElement === prompt)) return
  needed = high
  layAgain()
}

heed(heard)
new ResizeObserver(() => show(said())).observe(words)
document.fonts.addEventListener('loadingdone', () => show(said()))

/** The field of ComfyUI's own is covered only on a sheet where ours stands. Without this rule it is back. */
const cover = document.head.appendChild(document.createElement('style'))

standing((sheets, why) => {
  cover.textContent = ''
  const now = said()
  if (why === 'left' || !now || !document.documentElement.dataset.underlight) return
  own(now.node, 'words_by_hand', words, { grow: true, label: say('editor.idea') })
  const node = `:root[data-underlight-sheet] .lg-node[data-node-id="${now.node.id}"]`
  cover.textContent = `${node} [data-widget-name="${CSS.escape(now.box.name)}"] { display: none; }`
  look(true)
})
