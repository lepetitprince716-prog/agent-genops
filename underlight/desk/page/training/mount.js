import { h } from '../dom.js'
import { say } from '../server.js'
import { desk, show, view } from '../state.js'
import { newSheet } from '../actions.js'

/** The way from the desk to the trainings, and back with a finished style already on the next picture. */
view(() => {
  const row = document.querySelector('#top .more')
  if (row && desk.offers.has('open_training') && !row.querySelector('#open-training')) row.append(h('a', { class: 'button', id: 'open-training', href: '/underlight/training/' }, say('training.title.page')))
  const asked = new URLSearchParams(location.search)
  if (!desk.opened || !asked.has('wear')) return
  history.replaceState(null, '', location.pathname)
  newSheet()
  Object.assign(desk, { touched: { styles: [{ name: asked.get('wear'), strength: Number(asked.get('strength')) || 1 }] }, model: asked.get('model') ?? '', unsent: true })
  show()
})
