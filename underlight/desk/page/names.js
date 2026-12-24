import { h } from './dom.js'

/** "Carefully (Wan 2.2, 20 steps)" is what a choice does for the person, and what stands behind it. */
export const inTwo = name => { const [, wish, behind] = name.match(/^(.*?)\s*[（(](.*)[)）]$/) ?? [, name, '']; return { wish, behind } }

/** What a file is called without its folder and ending. */
export const fileName = path => path.split(/[\\/]/).at(-1).replace(/\.[^.]+$/, '')

export function named(name) {
  const { wish, behind } = inTwo(name)
  return [h('span', {}, wish), behind && h('small', {}, behind)]
}
