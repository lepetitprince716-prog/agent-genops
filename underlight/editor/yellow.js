const style = document.head.appendChild(document.createElement('style'))
const FILLED = '--input: var(--ul-you); --secondary: var(--ul-you); --component-node-widget-background: var(--ul-you); --node-foreground: var(--ul-youink); --foreground: var(--ul-youink); --muted-foreground: var(--ul-youink);'
const VALUE = 'border-radius: 2px; background: var(--ul-yellow); color: var(--ul-youink);'
const EDGED = 'box-shadow: inset 5px 0 var(--ul-you);'

/** The number of a setting lies on yellow, not the whole row; a text gets a yellow edge, because a page of yellow drowns the words. */
export function markYellow(places) {
  const box = ([node, name]) => `:root[data-underlight] .lg-node[data-node-id="${node}"] [data-widget-name="${name}"]`
  const rules = places.map(place => `${box(place)}:not(:has(textarea, [data-part=widget-value])) { ${FILLED} } ${box(place)} [data-part=widget-value]:not(input) { ${FILLED} ${VALUE} } ${box(place)} textarea { ${EDGED} }`).join('\n')
  // even the same rules once more make the browser work out the style of the whole page anew
  if (rules !== written) style.textContent = written = rules
}
let written = ''

const LONGEST = 700

/** The text in pieces `[words, changed]`: what somebody wrote into `before` is changed, and what they left alone is not. */
export function changedWords(before, now) {
  if (before === now) return [[now, false]]
  const [old, all] = [before, now].map(text => [...text.matchAll(/[\p{L}\p{N}_'\u2019-]+|[^\s\p{L}\p{N}]/gu)])
  const same = (one, other) => one !== undefined && one[0] === other?.[0]
  let head = 0, tail = 0
  while (same(old[head], all[head])) head++
  while (tail < Math.min(old.length, all.length) - head && same(old.at(-1 - tail), all.at(-1 - tail))) tail++
  const from = old.slice(head, old.length - tail).map(([word]) => word), to = all.slice(head, all.length - tail).map(([word]) => word)
  const kept = from.length && to.length && from.length < LONGEST && to.length < LONGEST ? inBoth(from, to) : new Set()
  const pieces = []
  let done = 0, inside = false
  const upTo = (place, changed) => {
    if (place > done) pieces.at(-1)?.[1] === changed ? (pieces.at(-1)[0] += now.slice(done, place)) : pieces.push([now.slice(done, place), changed])
    done = Math.max(done, place)
  }
  all.forEach(({ 0: word, index }, i) => {
    const changed = i >= head && i < all.length - tail && !kept.has(i - head)
    upTo(index, changed && inside)
    upTo(index + word.length, changed)
    inside = changed
  })
  upTo(now.length, false)
  return pieces
}

/** Which places of `to` belong to the longest row of words that both have in the same order. */
function inBoth(from, to) {
  const high = Array.from({ length: from.length + 1 }, () => new Uint16Array(to.length + 1))
  for (let i = from.length - 1; i >= 0; i--) for (let j = to.length - 1; j >= 0; j--) high[i][j] = from[i] === to[j] ? high[i + 1][j + 1] + 1 : Math.max(high[i + 1][j], high[i][j + 1])
  const kept = new Set()
  for (let i = 0, j = 0; i < from.length && j < to.length;) {
    if (from[i] === to[j]) kept.add(j++), i++
    else if (high[i + 1][j] >= high[i][j + 1]) i++
    else j++
  }
  return kept
}
