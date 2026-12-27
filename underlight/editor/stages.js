/** Adds a step to those kept. When there are more than `most`, the one goes that is missed least: the one with the nearest neighbours. */
export function keep(list, step, most) {
  list.push(step)
  list.sort((one, other) => one.share - other.share)
  if (list.length <= most) return
  let least = 1
  for (let i = 1; i < list.length - 1; i++) if (list[i + 1].share - list[i - 1].share < list[least + 1].share - list[least - 1].share) least = i
  list.splice(least, 1)
}

/** Turns the pixels of a line drawing into dark ink on nothing. False when it is no line drawing: nearly white, hardly any colour, some ink. */
export function intoInk(data) {
  let white = 0, ink = 0, colour = 0
  for (let i = 0; i < data.length; i += 4) {
    const low = Math.min(data[i], data[i + 1], data[i + 2]), high = Math.max(data[i], data[i + 1], data[i + 2])
    white += low > 215
    ink += high < 120
    colour += high - low
    data[i + 3] = Math.min(255, Math.max(0, (235 - (low + high) / 2) * 1.25))
    data[i] = data[i + 1] = data[i + 2] = 16
  }
  const many = data.length / 4
  return white / many >= .6 && ink / many >= .002 && colour / many <= 10
}
