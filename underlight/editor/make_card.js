import { app } from '/scripts/app.js'
import { answer, hear, language, loadWords, say } from './hub.js'

const COMMAND = 'Underlight.MakeCard'

const title = () => app.extensionManager.workflow?.activeWorkflow?.filename ?? ''

/** What is open here, and the very job ComfyUI would get for it now. Wires that only the page knows are in it. */
async function send(workflow = '') {
  const run = await app.graphToPrompt()
  return (await answer('open_workflow', { document: run.workflow, job: run.output, title: title(), workflow })).result
}

const tell = (severity, summary, detail) => app.extensionManager.toast.add({ severity, summary, detail, life: 9000 })

async function makeCard() {
  // A browser lets a tab open only while the click is fresh, and a large workflow is read longer than that.
  const tab = window.open('', '_blank')
  try {
    const read = await send(), address = `/underlight/?language=${language()}&workflow=${read.id ?? ''}`
    if (!tab) return location.assign(address)
    tab.location.replace(address)
    tell('success', title(), say('workshop.editor.made'))
  } catch (error) {
    tab?.close()
    tell('error', say('workshop.editor.make'), error.message)
  }
}

/** The desk could not be sure about a file and had it opened here. It is read as the page reads it, and the desk goes on. */
async function readExactly(workflow) {
  history.replaceState(null, '', location.pathname)
  try {
    const { document } = (await answer('workflow_document', { workflow })).result
    await app.loadGraphData(document, true, true, null)
    await new Promise(done => setTimeout(done, 1500))
    await send(workflow)
    tell('success', say('workshop.editor.read'), say('workshop.editor.read_back'))
  } catch (error) {
    tell('error', say('workshop.editor.read'), error.message)
  }
}

app.registerExtension({
  name: 'Underlight.MakeCard',
  commands: [{ id: COMMAND, icon: 'pi pi-id-card', label: () => say('workshop.editor.make'), function: makeCard }],
  menuCommands: [{ path: ['File'], commands: [COMMAND] }],
  getCanvasMenuItems: () => [null, { content: say('workshop.editor.make'), callback: makeCard }],
  async setup() {
    await loadWords()
    hear(message => { if (message.kind === 'send_workflow' && app.graph?._nodes.length && document.visibilityState === 'visible') send().catch(() => {}) })
    const wanted = new URLSearchParams(location.search).get('underlight_read')
    if (wanted) setTimeout(() => readExactly(wanted), 1200)
  }
})
