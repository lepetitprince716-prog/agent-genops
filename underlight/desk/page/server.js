let language = ''
let texts = {}
const heard = {}

export async function speak(wanted) {
  const answer = await (await fetch(`/underlight/texts/${wanted}`)).json()
  language = answer.language
  texts = answer.texts
  document.documentElement.lang = language
}

export const spoken = () => language

export function say(key, facts = {}) {
  return (texts[key] ?? key).replace(/\{(\w+)\}/g, (_, name) => worded(facts[name] ?? ''))
}

/** A fact that is itself a text comes as `{ text: key, ...its facts }`. */
const worded = fact => fact.text ? say(fact.text, fact) : fact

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

export async function ask(name, given = {}) {
  let going = true
  const slow = setTimeout(() => feel(() => going), 1000)
  try {
    const answer = await fetch(`/underlight/do/${name}?language=${language || navigator.language}`, {
      method: 'POST', headers: { 'X-Underlight': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(given)
    })
    return await answer.json().catch(() => ({ ok: false, trouble: { code: 'answer_broken', facts: {}, say: say('desk.answer_broken'), repairs: [{ do: 'check_computer', with: {}, say: say('desk.title.computer') }] } }))
  } catch {
    return { ok: false, closed: true, trouble: { code: 'comfy_not_running', facts: {}, say: say('desk.closed'), repairs: [] } }
  } finally {
    going = false
    clearTimeout(slow)
    heard.busy?.(false)
  }
}

export const offered = async () => new Set((await (await fetch('/underlight/operations')).json()).map(operation => operation.name))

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
