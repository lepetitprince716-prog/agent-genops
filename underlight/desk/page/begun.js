const PLACE = 'underlight-begun', MOST = 24, SOON = 250
const all = new Map(read())
let due = 0, leaves = false

/**
 * What was begun with a tool on a picture and is not made yet. It outlives the tool and a reload of the page, not the tab.
 * `had` is what was kept last, or null. `keep(work)` takes anything JSON can write; null when nothing is begun any more.
 */
export function begun(tool, picture) {
  const key = `${tool} ${picture}`
  return {
    had: all.get(key) ?? null,
    keep(work) {
      all.delete(key)
      if (work !== null) all.set(key, work)
      if (all.size > MOST) all.delete(all.keys().next().value)
      due ||= setTimeout(write, SOON)
      if (!leaves) addEventListener('pagehide', write)
      leaves = true
    }
  }
}

export const made = (tool, picture) => begun(tool, picture).keep(null)

function read() {
  try { return JSON.parse(sessionStorage.getItem(PLACE)).filter(one => Array.isArray(one) && typeof one[0] === 'string') } catch { return [] }
}

/** A browser gives a page only so much room. The oldest goes first. */
function write() {
  clearTimeout(due)
  due = 0
  for (let kept = [...all]; ; kept = kept.slice(1)) {
    try { return sessionStorage.setItem(PLACE, JSON.stringify(kept, short)) } catch { if (!kept.length) return }
  }
}

const short = (_, value) => typeof value === 'number' && !Number.isInteger(value) ? Math.round(value * 1e5) / 1e5 : value
