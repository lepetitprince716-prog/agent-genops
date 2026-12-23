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

export const known = key => key in texts

/** A trouble is stored in the language it happened in; tell it in the one the page speaks now. */
export function told(trouble) {
  const key = `trouble.${trouble.code}`
  return {
    ...trouble,
    say: known(key) ? say(key, trouble.facts) : trouble.say,
    repairs: trouble.repairs.map(repair => ({ ...repair, say: known(`${key}.${repair.do}`) ? say(`${key}.${repair.do}`, trouble.facts) : repair.say }))
  }
}

export async function ask(name, given = {}) {
  try {
    const answer = await fetch(`/underlight/do/${name}?language=${language || navigator.language}`, {
      method: 'POST', headers: { 'X-Underlight': '1', 'Content-Type': 'application/json' }, body: JSON.stringify(given)
    })
    return await answer.json().catch(() => ({ ok: false, trouble: { code: 'answer_broken', facts: {}, say: say('desk.answer_broken'), repairs: [{ do: 'check_computer', with: {}, say: say('desk.title.computer') }] } }))
  } catch {
    return { ok: false, closed: true, trouble: { code: 'comfy_not_running', facts: {}, say: say('desk.closed'), repairs: [] } }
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
  }
  socket.onclose = () => {
    if (lost) return
    lost = true
    isOpen = false
    heard.close?.()
    setTimeout(listen, 1500)
  }
}
