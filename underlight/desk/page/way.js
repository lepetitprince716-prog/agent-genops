import { h } from './dom.js'
import { known, say } from './server.js'
import { desk, drewWith, filmOf, isLettered, isWall, nameOf, pictureAt } from './state.js'
import { putOnTop } from './actions.js'
import { picturesOf } from './brothers.js'
import { icon } from './icons.js'
import { writes } from './taking.js'
import { numbersOf } from './wall/wall.js'

/**
 * The way of a picture, in the order one reads it: `[{ version, from, off }]`. `from` is the place of the version it came from.
 * The newest version and everything it came from are the main line. Whatever that line did not go on from is `off`, right after what it came from.
 */
export function way(versions) {
  const lying = versions.filter(version => version.picture), known = new Map(versions.map(version => [version.id, version])), children = new Map([[null, []]])
  const parent = version => {
    let before = known.get(version.source)
    while (before && !before.picture) before = known.get(before.source)
    return before ?? null
  }
  for (const version of lying) children.set(version, [])
  for (const version of lying) children.get(parent(version)).push(version)
  const main = new Set()
  for (let version = lying.at(-1); version; version = parent(version)) main.add(version)
  const rows = []
  const lay = (from, place) => {
    const next = children.get(from)
    for (const version of [...next.filter(one => !main.has(one)), ...next.filter(one => main.has(one))]) {
      rows.push({ version, from: place, off: !main.has(version) })
      lay(version, rows.length - 1)
    }
  }
  lay(null, -1)
  return rows
}

const bare = words => words.trim().replace(/[。.,，、]$/, '')

/** What was done, in the words of the person where they said it. */
function did(version, before) {
  const card = desk.cards.find(card => card.id === version.card)
  if (!version.card && filmOf(before)) return say('clip.keep_frame')
  if (!version.card) return desk.sheet.versions.some(other => !other.card && other.source === version.id) ? say('desk.whole_photo') : say('desk.title.yours')
  if (isWall(version) && version.settings.begins && JSON.stringify(version.settings.begins) !== JSON.stringify(before?.settings.begins)) return say('card.draft_wall.like', { numbers: numbersOf(version.settings.begins) })
  if (version.settings.begins?.numbers.length === 1 && isWall(before)) return say('card.draft_wall.number', { number: version.settings.begins.numbers[0] })
  const title = isLettered(version) && version.settings.poster?.shown?.[0]?.blocks.find(({ role }) => role === 'title')?.words
  if (title) return title
  const pictures = picturesOf(before), place = pictures.findIndex(({ file }) => file === version.picture)
  if (pictures.length > 1 && place >= 0) return say('card.draft_wall.number', { number: place + 1 })
  if (!before || !card) return version.idea || card?.name || ''
  const like = version.settings.like && version.settings.like !== before.settings.like && desk.cards.find(({ id }) => id === 'colours_from')
  if (like) return like.name
  if (version.idea && version.idea !== before.idea && writes(card)) {
    const added = version.idea.startsWith(bare(before.idea)) ? version.idea.slice(bare(before.idea).length).replace(/^[\s。.,，、]+/, '') : ''
    return added || version.idea
  }
  if (version.card !== before.card || !writes(card)) return card.name
  const now = drewWith(version), was = drewWith(before), turned = Object.keys(now).filter(name => name !== 'seed' && typeof now[name] !== 'object' && now[name] !== was[name])
  if (version.prompt !== before.prompt) return say('desk.wrote_yourself')
  return turned.length === 1 && known(`cards.dial.${turned[0]}`) ? `${say(`cards.dial.${turned[0]}`)} ${now[turned[0]]}` : turned.length || version.choice !== before.choice ? say('desk.tuned') : isWall(version) ? say('card.draft_wall.again', { count: version.pieces.length }) : say('desk.again')
}

export const wayKey = () => desk.sheet && [desk.sheet.id, desk.sheet.now, desk.sheet.versions.map(version => [version.id, version.picture])]

/** Every version by what was done, on one pencil line. A touch lays it on the table, and one goes on from there. */
export function trail() {
  const rows = way(desk.sheet.versions)
  return h('div', { class: 'steps', 'data-pen': 'way', 'data-facts': JSON.stringify(rows.map(({ from, off }) => [from, off])) }, ...rows.map(({ version, from, off }) => {
    const words = did(version, rows[from]?.version), now = version.id === desk.sheet.now, moves = filmOf(version)
    return h('button', { type: 'button', class: `step ${off ? 'off' : ''}`, title: words, 'aria-current': now ? 'true' : null, onclick: () => putOnTop(version.id) },
      h('span', { class: 'thumb' }, h('img', { src: pictureAt(nameOf(desk.sheet.id, version.id), version.picture, 160), alt: '', loading: 'lazy' }), moves && icon('play')), h('span', { class: version.idea?.includes(words) && 'theirs' }, words))
  }))
}
