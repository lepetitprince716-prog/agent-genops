import { $, fill, h } from './dom.js'
import { say, spoken } from './server.js'
import { drawnFromWords, nameOf, pictureAt, top, view } from './state.js'
import { putOnTop } from './actions.js'

/** Versions drawn from the same words belong together. The group on top is what the slip shows; the others lie above it. */
export function groups(versions) {
  const found = new Map()
  for (const version of versions) {
    const words = JSON.stringify([version.idea, version.prompt, version.added])
    found.set(words, [...(found.get(words) ?? []), version])
  }
  return [...found.values()]
}

export function thumbs(sheet, versions) {
  if (sheet.versions.length < 2) return null
  const worthSeeing = versions.filter(version => version.picture || version.id === sheet.now || ['waiting', 'drawing'].includes(version.state))
  if (!worthSeeing.some(version => version.id !== sheet.now)) return null
  return h('div', { class: 'thumbs' }, ...worthSeeing.map(version => h('button', {
    type: 'button', class: version.id === sheet.now ? 'now' : '', 'aria-current': version.id === sheet.now ? 'true' : null,
    'aria-label': say('desk.version', { number: version.id.slice(1) }), onclick: () => putOnTop(version.id)
  }, version.picture && h('img', { src: pictureAt(nameOf(sheet.id, version.id), version.picture, 160), alt: '', loading: 'lazy', onerror: event => event.target.remove() }))))
}

export const added = version => version.written_by && h('div', { class: 'added' },
  h('b', {}, say(version.added ? 'desk.added' : 'desk.wrote', { who: version.written_by })),
  version.added && h('p', {}, version.added))

view(({ sheet }) => {
  const place = $('others')
  const inHand = [top(), drawnFromWords(top())]
  const resting = sheet ? groups(sheet.versions).filter(group => !group.some(version => inHand.includes(version))) : []
  place.hidden = !resting.length
  fill(place, [spoken(), sheet?.id, resting.map(group => group.map(version => [version.id, version.picture]))], () => h('div', {}, ...resting.map(group => h('article', {},
    h('button', { type: 'button', class: 'said', onclick: () => putOnTop((group.findLast(version => version.picture) ?? group.at(-1)).id) }, h('span', {}, group[0].idea)), added(group[0]), thumbs(sheet, group)))))
})

new ResizeObserver(([{ target }]) => target.classList.toggle('longer', target.scrollHeight > target.clientHeight + 1)).observe($('others'))
