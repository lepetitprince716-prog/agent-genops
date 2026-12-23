import { compose, ranked, saying } from './compose.js'
import { show } from './draw.js'
import { HERE, HERE_VOICES, isPlain, faceFor, learn, load, needed, plainOf, stackOf } from './type.js'
import { read, scriptOf } from './words.js'

/** Runs in the browser without a window that sets the final letters. `asked` is written by `poster/setting.py`. */
const asked = JSON.parse(document.getElementById('asked').textContent)
learn(asked.faces)

async function propose() {
  const words = typeof asked.words === 'string' ? read(asked.words) : asked.words
  if (asked.was) return again(words)
  const voices = asked.voice ? [asked.voice] : Object.keys(asked.voices).filter(name => asked.voices[name].mood)
  const script = scriptOf(Object.values(words).join(''), asked.language)
  const fetched = asked.voice !== HERE && faceFor('plain', script) && voices.some(name => faceFor(name, script))
  if (!fetched) Object.assign(asked, { voice: '', voices: HERE_VOICES })
  const loaded = Promise.all(needed(words, fetched ? voices : [HERE], asked.language).map(load))
  if (!await loaded.then(() => true, error => { if (fetched) throw error })) return { no_typeface: true }
  if (!asked.tries) return { words, compositions: compose({ ...asked, words }) }
  const found = asked.tries.flatMap((one, part) => ranked({ ...asked, ...one, words, bare: !one.sheet, count: 1 }).map(({ cost, ...composition }) => ({ part, cost: cost + one.cost, composition })))
  return { best: found.sort((a, b) => a.cost - b.cost)[0] ?? null }
}

/** The poster somebody keeps, with these words. */
async function again(words) {
  const { scene, was, language } = asked, voices = { ...asked.voices, ...HERE_VOICES }, script = scriptOf(Object.values(words).join(''), language)
  const spoken = [...new Set(was.blocks.map(block => block.voice))], speaks = faceFor(was.voice, script)
  const loaded = Promise.all([...new Set([...spoken.flatMap(voice => stackOf(voice, was.script)), ...needed(words, speaks ? spoken : [HERE], language)])].map(load))
  if (!await loaded.then(() => true, error => { if (speaks && was.voice !== HERE) throw error })) return { no_typeface: true }
  const made = saying({ scene, voices, language }, speaks ? was : { ...was, voice: HERE, blocks: was.blocks.map(block => ({ ...block, voice: isPlain(block.voice) ? plainOf(HERE) : HERE })) }, words)
  return { words, compositions: made ? [{ ...made, blocks: made.blocks.filter(block => block.rows.length) }] : [] }
}

async function set(composition) {
  await Promise.all([...new Set(composition.blocks.flatMap(block => stackOf(block.voice, composition.script)))].map(load))
  show(document.getElementById('place'), composition)
  if (asked.mask) for (const holder of document.querySelectorAll('[data-behind]')) holder.style.cssText += `;-webkit-mask: url("mask.png") ${composition.at[0]}px ${composition.at[1]}px / 1000px ${composition.tall}px no-repeat`
}

if (asked.compositions) window.set = number => set(asked.compositions[number])
else window.pageReady = propose()
