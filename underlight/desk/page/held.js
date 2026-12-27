/**
 * What the page holds when somebody else changed the sheet while the person was still writing or turning here.
 * `mine` is what the page holds, `known` what the sheet held when the page last looked, `theirs` what it holds now.
 * What was not turned here follows the sheet; what was turned here stays.
 */
export function joined(mine, known, theirs) {
  const same = (one, other) => JSON.stringify(one) === JSON.stringify(other)
  const names = new Set([...Object.keys(mine), ...Object.keys(theirs)])
  return Object.fromEntries([...names].map(name => [name, same(mine[name], known[name]) ? theirs[name] : mine[name]]).filter(([, value]) => value !== undefined))
}
