import { app } from '/scripts/app.js'
import { ask } from './hub.js'

// A sheet from another computer is laid again for this one before the editor builds it. If that fails, it opens as it was saved.
app.registerExtension({
  name: 'Underlight.LayAgain',
  async beforeConfigureGraph(document) {
    if (!document?.extra?.underlight?.recipe) return
    const laid = (await ask('lay_again', { document }).catch(() => null))?.document
    if (!laid) return
    for (const key of Object.keys(document)) delete document[key]
    Object.assign(document, laid)
  },
})
