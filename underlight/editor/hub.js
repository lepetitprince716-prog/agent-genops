import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'

const LANGUAGES = { zh: 'zh-Hans', 'zh-TW': 'zh-Hant', ja: 'ja', ko: 'ko' }
let words = {}

export const language = () => LANGUAGES[app.extensionManager.setting.get('Comfy.Locale')] ?? 'en'

export async function loadWords() {
  words = (await (await api.fetchApi(`/underlight/texts/${language()}`)).json()).texts
}

export const say = (key, facts = {}) => (words[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => Array.isArray(facts[name]) ? facts[name].join(/^(zh|ja)/.test(language()) ? '、' : ', ') : facts[name] ?? '')

// The editor reads the name of a menu entry once, when an extension registers, so the words have to be there before that.
await loadWords().catch(() => {})

/** What an operation answers: `{ result, next }`. A trouble is thrown. @type {Served.Ask} */
export async function answer(operation, given) {
  const said = await api.fetchApi(`/underlight/do/${operation}?language=${language()}`, { method: 'POST', headers: { 'X-Underlight': '1' }, body: JSON.stringify(given) })
  const told = await said.json()
  if (told.trouble) throw Object.assign(new Error(told.trouble.say), { trouble: told.trouble })
  return told
}

/** @type {Served.Ask} */
export const ask = async (operation, given) => (await answer(operation, given)).result

export const hear = act => api.addEventListener('underlight', event => act(event.detail))

/** Keeps a word in this browser. ComfyUI's own drafts can take up all the room there is, and then it is forgotten with the page. */
export const remember = (where, name, value) => { try { where.setItem(name, value) } catch { /* nothing else changes */ } }
