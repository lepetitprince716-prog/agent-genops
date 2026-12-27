import { app } from '/scripts/app.js'
import { loadWords, say } from './hub.js'
import { wear } from './look.js'
import { skinFromPicture } from './from_picture.js'
import { canWear } from './plain.js'
import { SKINS } from './skins.js'
import * as sheet from './sheet.js'
import { standing } from './table.js'

const SKIN = 'Underlight.Skin', EVERYWHERE = 'Underlight.Everywhere', NODES = 'Comfy.VueNodes.Enabled'
let borrowed = null, lastPicture = ''

const settings = () => app.extensionManager.setting
const values = () => document.querySelector('#vue-app')?.__vue_app__?.config.globalProperties.$pinia?._s.get('setting')?.settingValues

/** Our sheets are drawn for the new nodes. They are switched on in this page's memory only; the person's own setting stays as it is. */
function borrowNewNodes(want) {
  const held = values()
  if (!held || want === Boolean(borrowed)) return
  if (!want) {
    if (borrowed.had) held[NODES] = borrowed.value
    else delete held[NODES]
    borrowed = null
  } else if (!settings().get(NODES)) {
    borrowed = { had: NODES in held, value: held[NODES] }
    held[NODES] = true
  }
}

async function skin() {
  const chosen = settings().get(SKIN)
  if (chosen !== 'picture' || !lastPicture) return SKINS[chosen] ?? SKINS.night
  const image = new Image()
  image.src = lastPicture
  try {
    await image.decode()
  } catch {
    return SKINS.night
  }
  return skinFromPicture(image, { dark: true })
}

/** Who comes for a sheet does not want ComfyUI's collection of templates over it. In this page's memory only: opened by itself, ComfyUI still shows them once. */
function skipFirstSteps() {
  const held = values()
  if (held && new URLSearchParams(location.search).has('underlight')) held['Comfy.TutorialCompleted'] = true
}

let turn = 0
async function dress() {
  const mine = ++turn, ours = Boolean(sheet.current()), shown = sheet.current()?.shown
  if (shown) lastPicture = `/api/view?${new URLSearchParams(shown)}`
  const wanted = (ours || settings().get(EVERYWHERE)) && await canWear(ours, dress) ? await skin() : null
  if (mine !== turn || ours !== Boolean(sheet.current())) return
  document.documentElement.toggleAttribute('data-underlight-sheet', ours && Boolean(wanted))
  wear(wanted)
  if (ours) await sheet.dress()
  else sheet.refresh()
}

standing((sheets, why) => {
  if (why === 'level' || why === 'window') return
  borrowNewNodes(why !== 'left')
  return dress()
})

app.registerExtension({
  name: 'Underlight.Sketchiii',
  init: skipFirstSteps,
  async beforeConfigureGraph(document) {
    borrowNewNodes(Boolean(document?.extra?.underlight))
  },
  async setup() {
    await loadWords()
    const add = setting => app.ui.settings.addSetting({ category: ['Underlight Sketchiii', say('editor.look'), setting.id], ...setting })
    add({ id: EVERYWHERE, name: say('editor.everywhere'), tooltip: say('editor.everywhere.why'), type: 'boolean', defaultValue: false, onChange: () => dress() })
    add({ id: SKIN, name: say('editor.skin'), type: 'combo', defaultValue: 'night', options: ['night', 'lit', 'picture'].map(value => ({ value, text: say(`editor.skin.${value}`) })), onChange: () => dress() })

    const run = app.queuePrompt.bind(app)
    app.queuePrompt = (...given) => {
      if (sheet.current()) sheet.beforeRun()
      return run(...given)
    }
    document.addEventListener('input', () => sheet.current() && setTimeout(sheet.refresh, 50), true)
    document.addEventListener('click', () => sheet.current() && setTimeout(sheet.refresh, 200), true)

    const address = new URLSearchParams(location.search), wanted = address.get('underlight')
    if (wanted !== null) openFirst(wanted, address.get('card'))
  },
})

/** With no tab from last time ComfyUI lays a workflow of its own there. Behind our sentence it would pass for the sheet, so the table stays empty. */
async function clearStart() {
  const its = window.comfyAPI?.defaultGraph, types = graph => graph?.nodes.map(({ id, type }) => `${id} ${type}`).sort().join()
  const { openWorkflows, activeWorkflow } = app.extensionManager.workflow
  if (its?.blankGraph && openWorkflows.length === 1 && activeWorkflow.isTemporary && types(app.graph) === types(its.defaultGraph)) await app.loadGraphData(its.blankGraph, true, true, activeWorkflow)
}

/** ComfyUI brings back the tabs of last time after our setup; a sheet opened before that would be buried by them. */
async function openFirst(wanted, card) {
  for (let tries = 0; tries < 200 && !(app.extensionManager.workflow?.tabsRestored && app.extensionManager.workflow.activeWorkflow); tries++) await new Promise(done => setTimeout(done, 50))
  borrowNewNodes(true)
  try {
    await sheet.open(wanted, '', card ? { empty_for: card } : {})
  } catch (error) {
    app.extensionManager.toast.add({ severity: 'warn', summary: error.message, life: 8000 })
    borrowNewNodes(false)
    await clearStart()
  }
}
