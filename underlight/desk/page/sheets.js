import { $, fill, h } from './dom.js'
import { say, spoken } from './server.js'
import { desk, nameOf, pictureAt, view } from './state.js'
import { lift, newSheet } from './actions.js'

view(() => {
  const place = $('sheets')
  const resting = desk.sheets.filter(sheet => sheet.id !== desk.sheet?.id)
  place.hidden = desk.firstStart || !desk.sheets.length
  place.setAttribute('aria-label', say('desk.sheets'))
  fill(place, [spoken(), Boolean(desk.sheet), resting], () => [
    desk.sheet && h('button', { type: 'button', class: 'blank', onclick: newSheet }, say('desk.new_sheet')),
    ...resting.map(sheet => h('button', { type: 'button', 'aria-label': sheet.title, onclick: () => lift(sheet.id) },
      sheet.picture ? h('img', { src: pictureAt(nameOf(sheet.id, sheet.picture), sheet.file, 320), alt: '', loading: 'lazy', onerror: event => event.target.replaceWith(h('span', {}, sheet.title)) }) : h('span', {}, sheet.title)))
  ])
})
