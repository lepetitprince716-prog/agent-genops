import { compose, ranked } from './compose.js'
import { show } from './draw.js'
import { HERE, HERE_VOICES, css, learn, load, needed, stackOf } from './type.js'
import { read } from './words.js'

/** Runs in the browser without a window that sets the final letters. `asked` is written by `poster/setting.py`. */
const asked = JSON.parse(document.getElementById('asked').textContent)
learn(asked.faces)
if (asked.voice === HERE) asked.voices = { ...asked.voices, ...HERE_VOICES }

async function propose() {
  const words = typeof asked.words === 'string' ? read(asked.words) : asked.words
  const voices = asked.voice ? [asked.voice] : Object.keys(asked.voices).filter(name => asked.voices[name].mood)
  const faces = needed(words, voices, asked.language)
  await Promise.all(faces.map(load))
  if (!asked.tries) return { words, compositions: compose({ ...asked, words }) }
  const found = asked.tries.flatMap((one, part) => ranked({ ...asked, ...one, words, bare: !one.sheet, count: 1 }).map(({ cost, ...composition }) => ({ part, cost: cost + one.cost, composition })))
  return { best: found.sort((a, b) => a.cost - b.cost)[0] ?? null }
}

async function set() {
  const { composition } = asked
  await Promise.all([...new Set(composition.blocks.flatMap(block => stackOf(block.voice, composition.script)))].map(load))
  show(document.getElementById('place'), composition)
  if (asked.mask) for (const holder of document.querySelectorAll('[data-behind]')) holder.style.cssText += `;-webkit-mask: url("mask.png") ${composition.at[0]}px ${composition.at[1]}px / 1000px ${composition.tall}px no-repeat`
}

window.pageReady = asked.composition ? set() : propose()
