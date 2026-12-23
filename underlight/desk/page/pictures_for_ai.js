import { h } from './dom.js'
import { say } from './server.js'

/** Chats take a picture from the clipboard as PNG only. */
async function asPng(src) {
  const image = await createImageBitmap(await (await fetch(src)).blob()), canvas = new OffscreenCanvas(image.width, image.height)
  canvas.getContext('2d').drawImage(image, 0, 0)
  return canvas.convertToBlob({ type: 'image/png' })
}

/** The words lie in the clipboard already. What they speak of is copied after them, one touch for each picture. */
export const pictures = all => all.length > 0 && h('div', { class: 'for-ai' }, ...all.map(src => {
  const words = h('span', {}, say('desk.copy.picture'))
  return h('button', { type: 'button', onclick: async () => {
    try {
      await navigator.clipboard.write([new ClipboardItem({ 'image/png': asPng(src) })])
      words.textContent = say('desk.copy.picture.done')
    } catch { window.open(src) }
  } }, h('img', { src, alt: '' }), words)
}))
