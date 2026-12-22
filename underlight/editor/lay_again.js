import { app } from '/scripts/app.js'

// A sheet from another computer is laid again for this one before the editor builds it. If that fails, it opens as it was saved.
app.registerExtension({
  name: 'underlight.lay_again',
  async beforeConfigureGraph(document) {
    if (!document?.extra?.underlight?.recipe) return
    const language = app.extensionManager.setting.get('Comfy.Locale') ?? navigator.language
    const answer = await fetch(`/underlight/do/lay_again?language=${language}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Underlight': '1' }, body: JSON.stringify({ document }),
    }).then(reply => reply.json()).catch(() => null)
    const laid = answer?.ok && answer.result.document
    if (!laid) return
    for (const key of Object.keys(document)) delete document[key]
    Object.assign(document, laid)
  },
})
