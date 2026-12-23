const MOST = 12, APART = 0.12

/** The colours a picture is made of, the largest first. Small strong ones count more than their size. */
export async function coloursOf(file) {
  const image = await createImageBitmap(file)
  const small = Math.min(1, 240 / Math.max(image.width, image.height))
  const sheet = new OffscreenCanvas(Math.max(1, Math.round(image.width * small)), Math.max(1, Math.round(image.height * small)))
  const on = sheet.getContext('2d')
  on.drawImage(image, 0, 0, sheet.width, sheet.height)
  return mainColours(on.getImageData(0, 0, sheet.width, sheet.height).data)
}

/** Whether there are colours to take: a line drawing and a grey scene have none. */
export function isColourful(image) {
  const on = new OffscreenCanvas(48, 48).getContext('2d')
  on.drawImage(image, 0, 0, 48, 48)
  const { data } = on.getImageData(0, 0, 48, 48)
  let strong = 0
  for (let at = 0; at < data.length; at += 4) strong += Math.max(data[at], data[at + 1], data[at + 2]) - Math.min(data[at], data[at + 1], data[at + 2]) > 30
  return strong > 48 * 48 * 0.05
}

export function mainColours(pixels) {
  const bins = new Map()
  for (let at = 0; at < pixels.length; at += 4) {
    if (pixels[at + 3] < 128) continue
    const key = pixels[at] >> 4 << 8 | pixels[at + 1] >> 4 << 4 | pixels[at + 2] >> 4
    const bin = bins.get(key) ?? bins.set(key, [0, 0, 0, 0]).get(key)
    bin[0] += pixels[at]; bin[1] += pixels[at + 1]; bin[2] += pixels[at + 2]; bin[3]++
  }
  const found = [...bins.values()].map(([red, green, blue, count]) => {
    const colour = [red, green, blue].map(sum => sum / count)
    return { colour, weight: count * (1 + 3 * (Math.max(...colour) - Math.min(...colour)) / 255) }
  }).sort((one, two) => two.weight - one.weight)
  const chosen = []
  for (const { colour } of found) {
    if (chosen.every(other => Math.hypot(...other.map((part, n) => part - colour[n])) > APART * 441)) chosen.push(colour)
    if (chosen.length === MOST) break
  }
  return chosen.map(colour => `#${colour.map(part => Math.round(part).toString(16).padStart(2, '0')).join('')}`)
}
