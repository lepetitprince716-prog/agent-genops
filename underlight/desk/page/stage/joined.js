/**
 * The stage when somebody else changed it while a hand was on it, or before what that hand did was written down.
 * `mine` is what lies here, `known` what both began from, `theirs` what the desk has now. What was moved here stays, everything else is theirs.
 */
export function joined(mine, known, theirs) {
  const [here, before, there] = [mine, known, theirs].map(stage => new Map(stage.things.map(thing => [thing.name, thing])))
  const things = [
    ...theirs.things.flatMap(thing => !here.has(thing.name) ? before.has(thing.name) ? [] : [thing] : [alike(here.get(thing.name), before.get(thing.name)) ? thing : here.get(thing.name)]),
    ...mine.things.filter(thing => !there.has(thing.name) && !alike(thing, before.get(thing.name)))
  ]
  const names = new Set(things.map(({ name }) => name)), held = [mine, known, theirs].map(stage => stage.held ?? [])
  const holds = [...new Set([...held[2].filter(name => held[0].includes(name) || !held[1].includes(name)), ...held[0].filter(name => !held[1].includes(name))])], { held: _, ...rest } = theirs
  return {
    ...rest, ...parts(mine, known, theirs, [['size']]),
    camera: { ...theirs.camera, ...parts(mine.camera, known.camera, theirs.camera, [['at', 'height', 'looks_at'], ['lens']]) },
    lamp: { ...theirs.lamp, ...parts(mine.lamp, known.lamp, theirs.lamp, Object.keys(theirs.lamp).map(name => [name])) },
    things: things.map(thing => thing.on && !names.has(thing.on) ? { ...thing, on: '' } : thing),
    ...holds.length && { held: holds }
  }
}

/** Names that mean one thing together go along together. */
const parts = (mine, known, theirs, together) => Object.assign({}, ...together.map(names => {
  const from = names.every(name => alike(mine[name], known[name])) ? theirs : mine
  return Object.fromEntries(names.map(name => [name, from[name]]))
}))

const inOrder = (_, value) => value && typeof value === 'object' && !Array.isArray(value) ? Object.fromEntries(Object.entries(value).sort(([one], [other]) => one < other ? -1 : 1)) : value
export const alike = (one, other) => JSON.stringify(one, inOrder) === JSON.stringify(other, inOrder)
