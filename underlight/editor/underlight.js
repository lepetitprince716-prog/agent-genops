import { app } from '/scripts/app.js'
import { hear, loadWords, say } from './hub.js'
import { wear } from './look.js'
import { skinFromPicture } from './from_picture.js'
import { canWear } from './plain.js'
import { SKINS } from './skins.js'
import * as sheet from './sheet.js'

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

let turn = 0
async function dress() {
  const mine = ++turn, ours = Boolean(sheet.current())
  const wanted = (ours || settings().get(EVERYWHERE)) && await canWear(ours, dress) ? await skin() : null
  if (mine !== turn || ours !== Boolean(sheet.current())) return
  document.documentElement.toggleAttribute('data-underlight-sheet', ours && Boolean(wanted))
  wear(wanted)
  if (ours) await sheet.dress()
  else sheet.refresh()
}

app.registerExtension({
  name: 'Underlight.Sketchiii',
  async beforeConfigureGraph(document) {
    borrowNewNodes(Boolean(document?.extra?.underlight))
  },
  afterConfigureGraph() {
    const shown = sheet.current()?.shown
    if (shown) lastPicture = `/api/view?${new URLSearchParams(shown)}`
    setTimeout(dress)
  },
  async setup() {
    await loadWords()
    const add = setting => app.ui.settings.addSetting({ category: ['Underlight Sketchiii', say('editor.look'), setting.id], ...setting })
    add({ id: EVERYWHERE, name: say('editor.everywhere'), tooltip: say('editor.everywhere.why'), type: 'boolean', defaultValue: false, onChange: () => dress() })
    add({ id: SKIN, name: say('editor.skin'), type: 'combo', defaultValue: 'night', options: ['night', 'lit', 'picture'].map(value => ({ value, text: say(`editor.skin.${value}`) })), onChange: () => dress() })

    const run = app.queuePrompt.bind(app)
    app.queuePrompt = (...given) => {
      if (sheet.current()) {
        if (sheet.unreadable()) return sheet.refresh(), Promise.resolve(false)
        sheet.beforeRun()
      }
      return run(...given)
    }
    const seen = new WeakSet()
    app.canvas.canvas.addEventListener('subgraph-opened', () => setTimeout(() => {
      if (!sheet.current() || seen.has(app.canvas.graph)) return
      seen.add(app.canvas.graph)
      sheet.fit()
    }, 300))
    hear(told => told.kind === 'sheet' && sheet.follow(told.sheet))
    document.addEventListener('input', () => sheet.current() && setTimeout(sheet.refresh, 50), true)
    document.addEventListener('click', () => sheet.current() && setTimeout(sheet.refresh, 200), true)

    const wanted = new URLSearchParams(location.search).get('underlight')
    if (wanted !== null) openFirst(wanted)
  },
})

/** ComfyUI brings back the tabs of last time after our setup; a sheet opened before that would be buried by them. */
async function openFirst(wanted) {
  for (let tries = 0; tries < 200 && !(app.extensionManager.workflow?.tabsRestored && app.extensionManager.workflow.activeWorkflow); tries++) await new Promise(done => setTimeout(done, 50))
  borrowNewNodes(true)
  try {
    await sheet.open(wanted)
  } catch (error) {
    app.extensionManager.toast.add({ severity: 'warn', summary: error.message, life: 8000 })
    borrowNewNodes(false)
  }
}
