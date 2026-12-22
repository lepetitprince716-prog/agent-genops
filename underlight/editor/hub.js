import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'

const LANGUAGES = { zh: 'zh-Hans', 'zh-TW': 'zh-Hant', ja: 'ja', ko: 'ko' }
let words = {}

export const language = () => LANGUAGES[app.extensionManager.setting.get('Comfy.Locale')] ?? 'en'

export async function loadWords() {
  words = (await (await api.fetchApi(`/underlight/texts/${language()}`)).json()).texts
}

export const say = (key, facts = {}) => (words[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => facts[name] ?? '')

export async function ask(operation, given) {
  const answer = await api.fetchApi(`/underlight/do/${operation}?language=${language()}`, { method: 'POST', headers: { 'X-Underlight': '1' }, body: JSON.stringify(given) })
  const told = await answer.json()
  if (told.trouble) throw Object.assign(new Error(told.trouble.say), { trouble: told.trouble })
  return told.result
}

export const hear = act => api.addEventListener('underlight', event => act(event.detail))
