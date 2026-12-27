/** What to write down so that one rating becomes the other: `{ rating, take_back }`, as `rate_wall` takes them. */
export function difference(before, now) {
  const rating = {}, take_back = {}
  if (now.best !== before.best) rating.best = now.best
  put(rating, 'kept', movedToTheEnd(before.kept, now.kept))
  put(take_back, 'kept', before.kept.filter(number => !now.kept.includes(number)))
  for (const name of ['passed', 'want', 'said']) {
    put(rating, name, without(now[name], before[name]))
    put(take_back, name, without(before[name], name === 'said' ? now.said.map(withoutPlace) : now[name], name === 'said' ? withoutPlace : one => one))
  }
  return { rating, take_back }
}

/** Whoever is kept once more goes to the end. So these are the fewest that have to be named for the order to come out. */
function movedToTheEnd(before, now) {
  let from = now.length
  while (String(before.filter(number => now.includes(number) && !now.slice(from).includes(number))) !== String(now.slice(0, from))) from--
  return now.slice(from)
}

/** A sentence is the same one wherever it points. */
const withoutPlace = ({ number, words }) => ({ number, words })

function without(list, others, as = one => one) {
  const left = others.map(one => JSON.stringify(one))
  return list.map(as).filter(one => {
    const at = left.indexOf(JSON.stringify(one))
    if (at >= 0) left.splice(at, 1)
    return at < 0
  })
}

const put = (into, name, list) => { if (list.length) into[name] = list }
