import { compose } from './compose.js'
import { show } from './draw.js'
import { css, learn, load, needed, stackOf } from './type.js'
import { read, scriptOf } from './words.js'

/** Runs in the browser without a window that sets the final letters. `asked` is written by `poster/setting.py`. */
const asked = JSON.parse(document.getElementById('asked').textContent)
learn(asked.faces)

async function propose() {
  const words = typeof asked.words === 'string' ? read(asked.words) : asked.words
  const voices = asked.voice ? [asked.voice] : Object.keys(asked.voices).filter(name => asked.voices[name].mood)
  const faces = needed(words, voices, asked.language)
  await Promise.all(faces.map(load))
  return { words, compositions: compose({ ...asked, words, there: () => 0 }) }
}

async function set() {
  const { composition } = asked
  const script = scriptOf(composition.blocks.map(block => block.words).join(''), asked.language)
  await Promise.all([...new Set(composition.blocks.flatMap(block => stackOf(block.voice, script)))].map(load))
  show(document.getElementById('place'), composition, asked.language)
  if (asked.mask) for (const holder of document.querySelectorAll('[data-behind]')) holder.style.cssText += `;-webkit-mask: url("mask.png") ${composition.at[0]}px ${composition.at[1]}px / 1000px ${composition.tall}px no-repeat`
}

window.pageReady = asked.composition ? set() : propose()
