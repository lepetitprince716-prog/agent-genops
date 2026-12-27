let language = ''
let texts = {}
const heard = {}

/** Null for no answer and for one that is no JSON, such as the page of an error of a proxy. */
const got = path => fetch(path).then(answer => answer.json()).catch(() => null)

/** False when the texts did not come. What was heard before stays. */
export async function speak(wanted) {
  const answer = await got(`/underlight/texts/${wanted}`)
  if (!answer?.texts) return false
  language = answer.language
  texts = answer.texts
  document.documentElement.lang = language
  document.getElementById?.('unread')?.remove()
  return true
}

/** `desk.answer_broken` once more, for a page that never got its texts. */
export const UNREAD = {
  "en": "ComfyUI is running, but it answered with an error. The check says what is wrong.",
  "zh-Hans": "ComfyUI 开着，但它回了一个错误。检查一下这台电脑，就知道哪里不对。",
  "zh-Hant": "ComfyUI 開著，但它回了一個錯誤。檢查一下這台電腦，就知道哪裡不對。",
  "ja": "ComfyUI は動いていますが、エラーが返ってきました。このパソコンを調べると原因が分かります。",
  "ko": "ComfyUI는 켜져 있지만 오류로 답했어요. 이 컴퓨터를 점검하면 원인을 알 수 있어요."
}

export function unread(wanted) {
  const [tongue, ...rest] = String(wanted || navigator.language).split('-')
  const theirs = tongue === 'zh' ? rest.some(part => ['Hant', 'TW', 'HK', 'MO'].includes(part)) ? 'zh-Hant' : 'zh-Hans' : tongue
  let note = document.getElementById('unread')
  if (!note) {
    note = Object.assign(document.createElement('p'), { id: 'unread', role: 'alert', onclick: () => note.remove() })
    note.style.cssText = 'position:fixed;inset:0;margin:auto;width:min(32em,90vw);height:max-content;text-align:center;z-index:99'
    document.body.append(note)
  }
  note.textContent = UNREAD[theirs] ?? UNREAD.en
  document.body.classList.remove('opening')
}

export const broken = () => ({ code: 'answer_broken', facts: {}, say: say('desk.answer_broken'), repairs: [{ do: 'check_computer', with: {}, say: say('desk.title.computer') }] })

export const spoken = () => language

export function say(key, facts = {}) {
  return (texts[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => worded(facts[name] ?? ''))
}

/** A fact that is itself a text comes as `{ text: key, ...its facts }`, and a row of things is joined as the language does it. */
const worded = fact => Array.isArray(fact) ? fact.map(worded).join(/^(zh|ja)/.test(language) ? '、' : ', ') : fact.text ? say(fact.text, fact) : fact

export const sentences = (...said) => said.filter(Boolean).join(/^(zh|ja)/.test(language) ? '' : ' ')

/** A file on a stick that is gone or in a cloud that is not there. Sending it would fail as if ComfyUI were closed. */
export const canBeRead = file => file.slice(0, 1).arrayBuffer().then(() => true, () => false)

export const known = key => key in texts

/** Rounds as `told_size` in `models/ready.py` does, so that page and chat say the same. */
export function size(bytes) {
  const [one, unit] = bytes >= 999.5e6 ? [1e9, 'GB'] : bytes >= 999.5e3 ? [1e6, 'MB'] : [1e3, 'KB']
  return `${new Intl.NumberFormat(language, { maximumFractionDigits: unit === 'GB' ? 1 : 0 }).format(bytes > 0 ? Math.max(bytes / one, 1) : 0)} ${unit}`
}

/** A trouble is stored in the language it happened in; tell it in the one the page speaks now. */
export function told(trouble) {
  const key = `trouble.${trouble.code}`
  return {
    ...trouble,
    say: known(key) ? say(key, trouble.facts) : trouble.say,
    details: known(`${key}.details`) ? say(`${key}.details`, trouble.facts) : trouble.details,
    repairs: trouble.repairs.map(repair => ({ ...repair, say: known(`${key}.${repair.do}`) ? say(`${key}.${repair.do}`, trouble.facts) : repair.say }))
  }
}

/** Some questions take long by themselves. A tiny one beside them tells whether ComfyUI answers at all, before three seconds are over. */
async function feel(going) {
  while (going()) {
    const busy = await fetch('/api/prompt', { signal: AbortSignal.timeout(1500) }).then(() => false, error => error.name === 'TimeoutError')
    if (going()) heard.busy?.(busy)
    await new Promise(done => setTimeout(done, 1500))
  }
}

/** `sent`: the same question, on its way already.
 * @type {Served.Ask} */
export async function ask(name, given = {}, sent = null) {
  let going = true
  const slow = setTimeout(() => feel(() => going), 1000)
  try {
    const answer = await (sent ?? fetch(`/underlight/do/${name}?language=${language || navigator.language}`, {
      method: 'POST', headers: { 'X-Underlight': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(given)
    }))
    return await answer.json().catch(() => ({ ok: false, trouble: broken() }))
  } catch {
    return { ok: false, closed: true, trouble: { code: 'comfy_not_running', facts: {}, say: say('desk.closed'), repairs: [] } }
  } finally {
    going = false
    clearTimeout(slow)
    heard.busy?.(false)
  }
}

/** Null when the list did not come. */
export const offered = async () => {
  const answer = await got('/underlight/operations')
  return Array.isArray(answer) ? new Set(answer.map(operation => operation.name)) : null
}

export function hear(kind, act) { heard[kind] = act }

let isOpen = false
export const listening = () => isOpen

export function listen() {
  let lost = false
  const socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
  socket.onopen = () => { isOpen = true; heard.open?.() }
  socket.onmessage = ({ data }) => {
    if (typeof data !== 'string') return
    const { type, data: message } = JSON.parse(data)
    if (type === 'underlight') heard[message.kind]?.(message)
    else if (type === 'status' && message.sid) heard.name?.(message.sid)
  }
  socket.onclose = () => {
    if (lost) return
    lost = true
    isOpen = false
    heard.close?.()
    setTimeout(listen, 1500)
  }
}
