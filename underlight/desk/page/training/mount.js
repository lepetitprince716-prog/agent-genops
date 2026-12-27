import { desk, show, view } from '../state.js'
import { newSheet } from '../actions.js'

/** The way back from the trainings, with a finished style already on the next picture. */
view(() => {
  const asked = new URLSearchParams(location.search)
  if (!desk.opened || !asked.has('wear')) return
  history.replaceState(null, '', location.pathname)
  newSheet()
  Object.assign(desk, { touched: { styles: [{ name: asked.get('wear'), strength: Number(asked.get('strength')) || 1 }] }, model: asked.get('model') ?? '', unsent: true })
  show()
})
