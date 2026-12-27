import { ask } from '../server.js'
import { desk, model, refused, show } from '../state.js'

/** Hearts on base models and LoRAs, as the server keeps them. */
export const loved = { base: [], style: [] }
let sets = []
export const keptSets = () => sets

let asked = false
export async function learn() {
  if (asked) return
  asked = true
  await Promise.all([learnSets(), desk.offers.has('list_loved') && ask('list_loved').then(({ ok, result }) => { if (ok) Object.assign(loved, result) })]) // eslint-disable-line own/heard -- without the hearts every list is still whole
  show()
}
async function learnSets() {
  if (!desk.offers.has('list_sets')) return
  const { ok, result } = await ask('list_sets') // eslint-disable-line own/heard -- without the sets every list is still whole
  if (ok) sets = result.sets
}
export const canKeep = () => desk.offers.has('keep_set')

export function love(kind, name) {
  const on = !loved[kind].includes(name)
  loved[kind] = on ? [...loved[kind], name] : loved[kind].filter(one => one !== name)
  show()
  void ask('love', { kind, name, on }).then(answer => {
    if (answer.ok) return
    loved[kind] = on ? loved[kind].filter(one => one !== name) : [...loved[kind], name]
    refused(answer)
  })
}

/** Everything about the sets goes to the server and comes back from there. */
export async function changeSets(name, given) {
  const answer = await ask(name, given)
  await learnSets()
  show()
  return answer.ok ? answer.result : null
}

/** One question at a time for each list; what was told before stays until the new answer is there. */
const lists = new Map()
export function listed(what, given) {
  const key = JSON.stringify([desk.card.id, model(), desk.finished, given]), its = lists.get(what) ?? { key: '', result: null }
  if (its.key !== key && desk.offers.has('open_drawer')) {
    lists.set(what, { ...its, key })
    ask('open_drawer', { what, card: desk.card.id, model: model(), ...given }).then(answer => {
      if (lists.get(what).key !== key) return
      if (!answer.ok) return refused(answer)
      lists.set(what, { key, result: answer.result })
      show()
    })
  }
  return (lists.get(what) ?? its).result
}
