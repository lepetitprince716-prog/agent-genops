// What is wrong with the page as it stands, seen from the boxes the browser made of it. Runs in the page and answers [[kind, where, words]].
// It knows no view and no part by name, so a new one is looked at from its first day.
function look(THEIRS) {
  const wide = innerWidth, high = innerHeight, wrong = []
  const up = one => one.parentElement ?? one.getRootNode().host ?? null
  const all = [], collect = root => { for (const one of root.querySelectorAll('*')) { all.push(one); if (one.shadowRoot) collect(one.shadowRoot) } }
  collect(document)
  const styles = new Map(), style = one => styles.get(one) ?? (styles.set(one, getComputedStyle(one)), styles.get(one))
  /** Words only a screen reader says are cut down to one point, or to none. */
  const heard = one => { for (let at = one; at; at = up(at)) if (style(at).clipPath === 'inset(50%)' || style(at).position === 'absolute' && at.offsetWidth <= 1 && at.offsetHeight <= 1) return true; return false }
  const shown = one => one.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && !heard(one)
  const kept = one => { for (let at = one; at; at = up(at)) if (at.inert || at.hasAttribute?.('data-loose') || at.getAttribute?.('aria-hidden') === 'true') return true; return false }
  const label = one => {
    const own = [...one.classList].filter(name => !/^(is|on|open|now)$|\d/.test(name)).slice(0, 2)
    return one.tagName.toLowerCase() + (one.id ? `#${one.id}` : '') + own.map(name => `.${name}`).join('')
  }
  const where = one => { const way = []; for (let at = one; at && at !== document.body && way.length < 3; at = up(at)) if (at.id || at.classList.length || at === one) way.unshift(label(at)); return way.join(' ') }
  const say = (kind, one, words = '') => wrong.push([kind, where(one), String(words).trim().replace(/\s+/g, ' ').slice(0, 80)])
  const scrolls = one => /auto|scroll/.test(style(one).overflowX + style(one).overflowY)
  const box = one => one.getBoundingClientRect()
  /** The part of the page through which something can be seen. What lies behind the edge of a box that scrolls can be reached. */
  function frame(one) {
    let left = 0, top = 0, right = wide, bottom = high, moves = false
    for (let at = up(one), stays = style(one).position; at && at !== document.documentElement; at = up(at)) {
      const its = style(at)
      if (stays === 'fixed') break
      if (its.position !== 'static') stays = its.position
      if (its.overflowX === 'visible' && its.overflowY === 'visible') continue
      const edge = box(at)
      if (scrolls(at)) moves = true
      left = Math.max(left, edge.left); top = Math.max(top, edge.top); right = Math.min(right, edge.right); bottom = Math.min(bottom, edge.bottom)
    }
    return { left, top, right, bottom, moves }
  }

  // 1. The page itself never moves sideways.
  if (document.scrollingElement.scrollWidth > wide + 1 && ![document.documentElement, document.body].some(one => /hidden|clip/.test(style(one).overflowX))) wrong.push(['wide', 'html', `${document.scrollingElement.scrollWidth} > ${wide}`])

  // 2. Every line of words: said in full, no name out of the code, on no other line.
  const lines = []
  for (const one of all) {
    if (/^(SCRIPT|STYLE|TEXTAREA|OPTION|SVG|TITLE|NOSCRIPT)$/i.test(one.tagName) || one.closest?.('svg')) continue
    const own = [...one.childNodes].filter(node => node.nodeType === 3 && node.data.trim())
    if (!own.length || !shown(one)) continue
    for (const node of own) {
      const words = node.data.trim(), range = document.createRange()
      range.selectNodeContents(node)
      if (/^[a-z_]+(\.[a-z_0-9]+){1,6}$/.test(words) && !/\.(png|jpe?g|webp|json|pth|py|html?|txt|mp4|safetensors|cube|psd|com|org|net|ai|io|co)$/.test(words)) say('key', one, words)
      if (/\bundefined\b|\bNaN\b|\[object |\{\w+\}|\d\.\d{6}/.test(words)) say('raw', one, words)
      if (kept(one)) continue
      const edge = frame(one)
      for (const line of range.getClientRects()) {
        if (line.width < 2 || line.height < 2) continue
        const seen = Math.min(line.right, edge.right) - Math.max(line.left, edge.left), deep = Math.min(line.bottom, edge.bottom) - Math.max(line.top, edge.top)
        const ellipsis = style(one).textOverflow === 'ellipsis' || style(one).webkitLineClamp !== 'none'
        if (deep > 2 && seen > 2 && seen < line.width - 2 && !edge.moves && !ellipsis) say('cut', one, words)
        else if (seen > 2 && deep > line.height * .2 && deep < line.height * .7 && !edge.moves && line.bottom < high) say('half', one, words)
        if (deep > 2 && seen > 2) lines.push({ one, words, left: Math.max(line.left, edge.left), right: Math.min(line.right, edge.right), top: Math.max(line.top + line.height * .2, edge.top), bottom: Math.min(line.bottom - line.height * .2, edge.bottom) })
      }
    }
  }
  const top = (x, y) => { let hit = document.elementFromPoint(x, y); while (hit?.shadowRoot) { const inner = hit.shadowRoot.elementFromPoint(x, y); if (!inner || inner === hit) break; hit = inner } return hit }
  const holds = (outer, inner) => { for (let at = inner; at; at = up(at)) if (at === outer) return true; return false }
  /** What lies between a thing and the box it shares with another one. */
  const layer = (one, other) => { const way = []; for (let at = one; at && !holds(at, other); at = up(at)) way.push(at); return way }
  /** The same, with the sheets of paper that only lie beside the words in their box. */
  const between = (one, other, x, y) => layer(one, other).flatMap(at => [at, ...[...at.children].filter(its => !holds(its, one) && /absolute|fixed/.test(style(its).position) && inside(box(its), x, y))])
  const inside = (at, x, y) => at.left <= x && at.right >= x && at.top <= y && at.bottom >= y
  const pen = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true })
  const alpha = colour => { pen.clearRect(0, 0, 1, 1); pen.fillStyle = colour; pen.fillRect(0, 0, 1, 1); return pen.getImageData(0, 0, 1, 1).data[3] / 255 }
  const painted = one => { const its = style(one); return alpha(its.backgroundColor) > .5 || its.backgroundImage !== 'none' || its.backdropFilter !== 'none' || one.tagName === 'DIALOG' || ['::before', '::after'].some(part => { const own = getComputedStyle(one, part); return own.content !== 'none' && own.position === 'absolute' && (own.backgroundImage !== 'none' || alpha(own.backgroundColor) > .5) }) }
  lines.sort((a, b) => a.left - b.left)
  for (let n = 0; n < lines.length; n++) for (let m = n + 1; m < lines.length && lines[m].left < lines[n].right - 2; m++) {
    const a = lines[n], b = lines[m]
    const across = Math.min(a.right, b.right) - Math.max(a.left, b.left), down = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top)
    if (across < 3 || down < 2 || a.one === b.one) continue
    const x = Math.max(a.left, b.left) + across / 2, y = Math.max(a.top, b.top) + down / 2, hit = top(x, y)
    if (!hit) continue
    const [upper, lower] = holds(a.one, hit) ? [a, b] : holds(b.one, hit) ? [b, a] : []
    if (upper && !between(upper.one, lower.one, x, y).some(painted)) say('over', upper.one, `${upper.words.slice(0, 36)} | ${lower.words.slice(0, 36)}`)
  }

  // Words stand out from the one colour behind them. Over a picture nobody can say.
  const colour = said => { pen.clearRect(0, 0, 1, 1); pen.fillStyle = said; pen.fillRect(0, 0, 1, 1); return [...pen.getImageData(0, 0, 1, 1).data] }
  const light = ([r, g, b]) => [r, g, b].map(one => one / 255).map(one => one <= .04045 ? one / 12.92 : ((one + .055) / 1.055) ** 2.4).reduce((sum, one, n) => sum + one * [.2126, .7152, .0722][n], 0)
  for (const one of new Set(lines.map(({ one }) => one))) {
    let ground = null, through = 1
    for (let at = one; at && !ground; at = up(at)) {
      const its = style(at), own = colour(its.backgroundColor)
      through *= Number(its.opacity)
      if (its.backgroundImage !== 'none' || its.backdropFilter !== 'none' || its.mixBlendMode !== 'normal' || [...at.children].some(other => !holds(other, one) && /absolute|fixed/.test(style(other).position)) || ['::before', '::after'].some(part => getComputedStyle(at, part).content !== 'none' && getComputedStyle(at, part).position === 'absolute') || own[3] > 8 && own[3] < 250) break
      if (own[3] >= 250) ground = own
    }
    if (!ground || one.closest(':disabled, [aria-disabled=true]')) continue
    const ink = colour(style(one).color), much = ink[3] / 255 * through, seen = ink.slice(0, 3).map((part, n) => part * much + ground[n] * (1 - much))
    const [more, less] = [light(seen), light(ground)].sort((a, b) => b - a), contrast = (more + .05) / (less + .05)
    if (contrast < 3) say('pale', one, `${contrast.toFixed(1)} ${one.innerText?.slice(0, 40)}`)
  }

  // 3. Everything one can press has a name, can be reached, and is not smaller than a fingertip's middle.
  const presses = all.filter(one => one.matches('button, a[href], input, select, textarea, summary, [role=button], [role=slider], [tabindex="0"]') && shown(one) && !one.disabled && !kept(one))
  for (const one of presses) {
    const at = box(one)
    if (at.width < 1 || at.height < 1) continue
    const name = one.getAttribute('aria-label') || one.getAttribute('aria-labelledby') || one.title || one.innerText?.trim() || one.placeholder || one.labels?.[0]?.innerText || one.querySelector?.('img[alt]')?.alt
    if (!name) say('nameless', one)
    const edge = frame(one), left = Math.max(at.left, edge.left), right = Math.min(at.right, edge.right), above = Math.max(at.top, edge.top), below = Math.min(at.bottom, edge.bottom)
    if (right - left < 2 || below - above < 2) { if (!edge.moves && !document.querySelector('dialog[open]') && (at.right > wide + 1 || at.left < -1 || at.top > high && document.scrollingElement.scrollHeight <= high + 1)) say('away', one, name); continue }
    if (one.matches('input[type=range], input[type=file]') || style(one).pointerEvents === 'none' || (below - above) < at.height * .6) continue
    const spots = [.5, .25, .75].flatMap(x => [.5, .3, .7].map(y => top(left + (right - left) * x, above + (below - above) * y)))
    if (!spots.some(hit => hit && (holds(one, hit) || [...one.labels ?? []].some(its => holds(its, hit))))) {
      const over = spots.find(Boolean)
      const size = over && !holds(over, one) ? layer(over, one).map(box).reduce((most, its) => Math.max(most, its.width * its.height), 0) : Infinity
      // A whole panel that lies over the page was opened there. A small thing that hides a button is a fault.
      if (size < 4 * at.width * at.height && !layer(over, one).some(its => its.querySelectorAll('button, input, a').length > 1 || (edge.moves || document.scrollingElement.scrollHeight > high + 1) && style(its).position === 'sticky')) say('covered', one, `${name ?? ''} under ${where(over)}`)
    }
  }

  // 4. In a language with letters of its own no sentence is left in English. What the person wrote, and names, may be.
  const own = { zh: /\p{Script=Han}/u, ja: /[\p{Script=Han}\p{Script=Hiragana}\p{Script=Katakana}]/u, ko: /\p{Script=Hangul}/u }[document.documentElement.lang.slice(0, 2)]
  const told = new Set(lines.map(({ one }) => one))
  if (own) for (const one of told) {
    const words = one.innerText?.trim() ?? ''
    if (!own.test(words) && /[a-z]+ (?:[a-z]+ ){2,}[a-z]+/.test(words) && !one.closest('[lang], [data-theirs]') && !THEIRS.some(theirs => theirs.includes(words.replace(/[….]+$/, '')))) say('english', one, words)
  }

  // What the desk itself says is said in full, not up to three points. known.json names the places where it is not.
  for (const one of told) {
    const words = one.innerText?.trim() ?? '', its = style(one)
    const over = its.textOverflow === 'ellipsis' && one.scrollWidth > one.clientWidth + 1 || its.webkitLineClamp !== 'none' && one.scrollHeight > one.clientHeight + 2
    if (over && !THEIRS.some(theirs => theirs.startsWith(words.slice(0, 12))) && !/\.(png|jpe?g|webp|json|safetensors)$/.test(words)) say('short', one, words)
  }

  // 5. A picture keeps its shape, and a sheet of paper has something on it.
  for (const one of all) {
    if (one.tagName === 'IMG' && one.naturalWidth && shown(one) && style(one).objectFit === 'fill') {
      const at = box(one), shape = one.offsetWidth / one.offsetHeight / (one.naturalWidth / one.naturalHeight)
      if (at.width > 24 && at.height > 24 && Math.abs(shape - 1) > .04) say('squeezed', one, shape.toFixed(2))
    }
    if (/^(P|DIV|SECTION|LI|ASIDE|HEADER|FOOTER)$/.test(one.tagName) && one.offsetWidth > 80 && one.offsetHeight > 7 && shown(one) && !kept(one) && !one.innerText?.trim() && alpha(style(one).backgroundColor) > .5 && style(one).backgroundImage === 'none') {
      if (!one.querySelector('img, svg, canvas, video, input, textarea, button') && !['::before', '::after'].some(part => getComputedStyle(one, part).content !== 'none') && !one.shadowRoot) say('empty', one, `${one.offsetWidth} x ${one.offsetHeight}`)
    }
    if (one.tagName === 'BUTTON' && shown(one) && !kept(one) && wide < 800) {
      const at = box(one), x = (at.left + at.right) / 2, y = (at.top + at.bottom) / 2
      if (Math.min(at.width, at.height) < 20 && Math.max(at.width, at.height) < 32 && top(x, y) && holds(one, top(x, y)) && [[0, -9.5], [0, 9.5], [-9.5, 0], [9.5, 0]].some(([right, down]) => !holds(one, top(x + right, y + down)))) say('small', one, `${Math.round(at.width)} x ${Math.round(at.height)}`)
    }
  }

  // 6. Every picture came, and no name of an element is given twice.
  for (const one of all) if (one.tagName === 'IMG' && shown(one) && one.src && one.complete && !one.naturalWidth) say('picture', one, one.getAttribute('src'))
  const ids = all.filter(one => one.id && one.getRootNode() === document).map(one => one.id)
  for (const id of new Set(ids.filter((id, n) => ids.indexOf(id) !== n))) wrong.push(['twice', `#${id}`, ''])
  for (const one of performance.getEntriesByType('resource')) if (one.responseStatus >= 400) wrong.push(['gone', new URL(one.name).pathname.replace(/@[0-9a-f]+/, ''), one.responseStatus])
  return wrong
}

look([])
