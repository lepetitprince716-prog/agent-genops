import { app } from '/scripts/app.js'
import { ask, language, loadWords, say } from './hub.js'

const OPEN = 'underlight drawer'
/** Which drawer a node opens, and which of its fields hold what was chosen. */
const NODES = {
  UnderlightBase: ['base', /^base$/], UNETLoader: ['base', /^unet_name$/, 'diffusion_models'], CheckpointLoaderSimple: ['base', /^ckpt_name$/, 'checkpoints'],
  UnderlightStyle: ['style', /^style$/, /^strength$/], LoraLoader: ['style', /^lora_name$/, /^strength_(model|clip)$/], LoraLoaderModelOnly: ['style', /^lora_name$/, /^strength_model$/],
  LoadLoraModel: ['style', /(^|\.)lora(_name)?$/, /(^|\.)strength(_model)?$/],
  UnderlightPicture: ['picture', /^picture$/], LoadImage: ['picture', /^image$/]
}

const words = loadWords()

app.registerExtension({
  name: 'Underlight.Drawers',
  commands: [{ id: 'Underlight.SaveForAnyone', icon: 'pi pi-share-alt', label: () => say('drawers.save_for_anyone'), function: saveForAnyone }],
  menuCommands: [{ path: ['File'], commands: ['Underlight.SaveForAnyone'] }],
  async nodeCreated(node) {
    const known = NODES[node.comfyClass]
    if (!known) return
    const button = node.addWidget('button', OPEN, null, () => openFor(node, known), { serialize: false })
    button.serialize = false
    await words
    button.label = say(`drawers.open.${known[0]}`)
    node.setDirtyCanvas?.(true, true)
  },
  loadedGraphNode(node) {
    if (NODES[node.comfyClass]) node.setSize([node.size[0], Math.max(node.size[1], node.computeSize()[1])])
  }
})

async function openFor(node, [on, field, more]) {
  const { openDrawers } = await import('/underlight/page/drawers/drawers.js')
  const fields = () => node.widgets.filter(widget => field.test(widget.name))
  const shelf = typeof more === 'string' ? more : ''
  openDrawers({
    on, shelf, language: language(), model: on === 'style' ? baseAbove(node) ?? '-' : fields()[0]?.value || '-',
    styles: on === 'style' ? fields().filter(widget => widget.value).map(widget => ({ name: widget.value, strength: 1 })) : [],
    choose({ file, strength }) {
      set(node, fields().find(widget => !widget.value || widget.value === 'None') ?? fields()[0], on === 'picture' ? `${file} [output]` : file)
      if (strength !== undefined && more instanceof RegExp) for (const widget of node.widgets.filter(widget => more.test(widget.name)).slice(0, node.comfyClass === 'LoraLoader' ? 2 : 1)) set(node, widget, strength)
    }
  })
}

function set(node, widget, value) {
  if (!widget) return
  const before = widget.value
  const list = widget.options?.values
  if (Array.isArray(list) && !list.includes(value)) list.push(value)
  widget.value = value
  widget.callback?.(value, app.canvas, node)
  node.onWidgetChanged?.(widget.name, value, before, widget)
  app.graph.setDirtyCanvas(true, true)
}

/** The base model that reaches a style node, by following its wire upwards. */
function baseAbove(node) {
  for (let steps = 0; node && steps < 50; steps++) {
    const slot = node.inputs?.findIndex(input => input.type === 'MODEL') ?? -1
    const known = node.widgets?.find(widget => ['base', 'unet_name', 'ckpt_name'].includes(widget.name))
    if (known) return known.value
    if (slot < 0) return null
    node = node.getInputNode(slot)
  }
  return null
}

async function saveForAnyone() {
  const toast = (severity, summary) => app.extensionManager.toast.add({ severity, summary, life: 8000 })
  try {
    const { document: graph, packs } = await ask('for_anyone', { document: (app.rootGraph ?? app.graph).serialize() })
    if (packs.length && !await app.extensionManager.dialog.confirm({ title: say('drawers.save_for_anyone'), message: say('drawers.save_for_anyone.needs', { packs: packs.join(', ') }) })) return
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(new Blob([JSON.stringify(graph, null, 1)], { type: 'application/json' })), download: 'for-anyone.json' })
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 10000)
    toast('info', say(packs.length ? 'drawers.save_for_anyone.saved' : 'drawers.save_for_anyone.done'))
  } catch (error) {
    toast('warn', error.message)
  }
}
