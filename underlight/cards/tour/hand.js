/** Runs in the page, just before the button is pressed: what every tool keeps, whatever it does. Answers with a sentence for each thing it does not. */
async function rules({ card, words, touched = Boolean(words) }) {
  const { desk } = await import('/underlight/page/state.js')
  const { say } = await import('/underlight/page/server.js')
  const told = [], all = css => { const out = [], walk = root => { out.push(...root.querySelectorAll(css)); for (const one of root.querySelectorAll('*')) if (one.shadowRoot) walk(one.shadowRoot) }; walk(document); return out }
  const box = one => one.getBoundingClientRect(), round = Math.round
  const seen = one => one.checkVisibility({ visibilityProperty: true }) && box(one).width > 1 && box(one).height > 1
  const up = one => one.parentElement ?? one.getRootNode().host ?? null
  const sheetOf = one => { while (one && !one.matches('.sheet')) one = up(one); return one }
  const within = one => Boolean(sheetOf(one)?.closest('#table'))
  const rolls = one => { while ((one = up(one))) if (/auto|scroll/.test(getComputedStyle(one).overflowX) && one.scrollWidth > one.clientWidth + 1) return true; return false }
  const nameOf = one => one ? one.id || one.className || one.tagName : 'none', text = one => one.textContent.trim()
  const its = desk.cards.find(one => one.id === card), classes = document.body.classList, rest = classes.contains('rest'), plain = rest && !classes.contains('taken')

  // the lit sheet has title, values and button
  const lit = all('.sheet[data-lamp]').filter(seen), sheet = lit[0]
  if (lit.length !== 1) told.push(`light: ${lit.length} sheets are lit (${lit.map(nameOf).join(' | ')})`)
  const keys = all('.key').filter(one => seen(one) && !one.matches('.low') && within(one)), key = keys[0]
  if (keys.length !== 1) told.push(`button: ${keys.length} main buttons (${keys.map(one => text(one).slice(0, 20)).join(' | ')})`)
  if (key && sheetOf(key) !== sheet) told.push(`light: the button lies on ${nameOf(sheetOf(key))}, lit is ${nameOf(sheet)}`)

  // title and way out in one line
  if (!plain) {
    const title = all('h2').filter(one => seen(one) && sheetOf(one) === sheet)[0], never = say('desk.never_mind')
    if (!title || text(title) !== its?.name) told.push(`title: "${title ? text(title) : ''}" for "${its?.name}"`)
    const outs = all('button, a').filter(one => seen(one) && text(one) === never), out = outs[0]
    if (outs.length !== 1) told.push(`way out: ${outs.length} times "${never}"`)
    if (out && sheet) {
      if (!out.querySelector('svg')) told.push('way out: without its arrow')
      if (sheetOf(out) !== sheet) told.push(`way out: lies on ${nameOf(sheetOf(out))}`)
      const line = title && box(title), at = box(out), edge = box(sheet)
      if (line && Math.abs(line.y + line.height / 2 - at.y - at.height / 2) > 12) told.push(`way out: ${round(at.y - line.y)} below the title`)
      if (edge.right - at.right > 32) told.push(`way out: ${round(edge.right - at.right)} from the right edge`)
      if (line && line.x - edge.x > 32) told.push(`title: ${round(line.x - edge.x)} from the left edge`)
    }
  }

  // one mark for what is chosen
  const chosen = [...all('[aria-pressed=true], [aria-checked=true]'), ...all('input[type=radio]:checked').map(one => one.closest('label') ?? one)].filter(one => seen(one) && within(one) && !one.matches('.spot, .swatch, .letters'))
  const paint = one => { const said = getComputedStyle(one).backgroundColor, [r, g, b, a = 1] = said.match(/[\d.]+/g).map(Number), by = said.startsWith('color') ? 255 : 1; return { r: r * by, g: g * by, b: b * by, a } }
  for (const one of chosen) {
    const what = text(one).slice(0, 24) || one.getAttribute('aria-label') || one.className
    if (![...(one.closest('li') ?? one).querySelectorAll('svg.ring-line')].some(seen)) told.push(`mark: "${what}" has no ring`)
    const small = one.querySelector('img, b[style], canvas'), mark = one.querySelector('svg.ring-line')
    if (small && mark && text(one) && box(mark).top < box(small).top + box(small).height / 2) told.push(`mark: "${what}" is ringed with its picture, not by its name`)
    const other = [...one.parentElement.children].find(two => two !== one && two.matches('[aria-pressed=false], [aria-checked=false]'))
    if (paint(one).a > .05 && !(other && getComputedStyle(other).backgroundColor === getComputedStyle(one).backgroundColor)) told.push(`mark: "${what}" lies on ${getComputedStyle(one).backgroundColor}`)
  }
  if (!touched) for (const one of all('*')) {
    if (!within(one) || !seen(one) || one.closest('.first, .mini, svg')) continue
    const { r, g, b, a } = paint(one)
    if (a > .5 && r > 200 && g > 170 && b < 150) told.push(`yellow without a hand on it: ${nameOf(one)} "${text(one).slice(0, 24)}"`)
  }

  // the sentence is whole: five lines, or four in the large letters of an empty desk where the window is low
  const fields = all('textarea, input').filter(one => seen(one) && within(one))
  for (const one of fields) {
    if (!words || one.value.trim() !== words) continue
    if (one.tagName === 'INPUT') { told.push('slip: one line'); continue }
    const style = getComputedStyle(one), line = parseFloat(style.lineHeight), lines = (one.clientHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom)) / line
    if (one.scrollHeight > one.clientHeight + 3 && lines < (rest && innerHeight < 920 ? 3.6 : 4.6)) told.push(`slip: ${lines.toFixed(1)} lines of ${(one.scrollHeight / line).toFixed(1)}`)
    if (one.getRootNode().activeElement !== one && one.scrollTop) told.push('slip: does not show its beginning')
  }

  // the sentence comes first under the title, unless the picture lies on the same sheet
  const slip = fields.find(one => one.closest('.slip') && sheetOf(one) === sheet), name = all('h2').find(one => seen(one) && sheetOf(one) === sheet)
  if (slip && name && !plain && !sheet.matches('.with-tool')) {
    const above = all('p, label, button, img').filter(one => seen(one) && sheetOf(one) === sheet && !one.contains(slip) && box(one).top > box(name).bottom && box(one).bottom < box(slip).top)
    if (above.length) told.push(`slip: ${above.length} things lie between it and the title, "${text(above[0]).slice(0, 24)}"`)
  }
  for (const one of chosen) {
    const mark = one.querySelector('svg.ring-line')
    if (!mark || !text(one)) continue
    const range = document.createRange()
    range.selectNodeContents(mark.parentElement)
    range.setStartAfter(mark)
    const wide = range.getBoundingClientRect().width
    if (box(mark).width > wide + 60) told.push(`mark: the ring of "${text(one).slice(0, 24)}" is ${round(box(mark).width)} wide, its words ${round(wide)}`)
  }
  for (const one of all('input, p, span, a').filter(seen)) if (/^([A-Z]:\\|\/(home|Users)\/)/.test(one.value ?? text(one))) told.push(`path: ${nameOf(one)} shows where the computer keeps its files`)

  // the way out and the button are there together, without rolling
  const never = say('desk.never_mind'), leaves = !plain && all('button, a').find(one => seen(one) && text(one) === never), shows = one => {
    const at = box(one), x = at.x + at.width / 2, y = at.y + at.height / 2
    let top = document.elementFromPoint(x, y)
    for (let next; top?.shadowRoot && (next = top.shadowRoot.elementFromPoint(x, y)) && next !== top;) top = next
    return at.top >= 0 && at.bottom <= innerHeight && one.contains(top)
  }
  if (leaves && !shows(leaves)) told.push('way out: one has to roll to it')
  if (key && !shows(key)) told.push('button: one has to roll to it')

  // the one button, bottom right
  if (key && sheet) {
    key.scrollIntoView({ block: 'nearest' })
    const at = box(key), edge = box(sheet)
    if (edge.right - at.right > 36) told.push(`button: ${round(edge.right - at.right)} from the right edge`)
    for (const slip of all('textarea').filter(one => seen(one) && sheetOf(one) === sheet)) if (at.top < box(slip).bottom - 2) told.push(`button: beside or over the words, ${round(box(slip).bottom - at.top)}`)
    const low = all('button, input, textarea, label').filter(one => seen(one) && one !== key && sheetOf(one) === sheet && box(one).top > at.bottom - 2 && shows(one))
    if (low.length) told.push(`button: ${low.length} controls lie under it, "${text(low[0]).slice(0, 20)}"`)
    const mid = document.elementFromPoint(at.x + at.width / 2, at.y + at.height / 2)
    if (mid && !key.contains(mid) && mid !== key.getRootNode().host) told.push(`button: ${nameOf(mid)} lies over it`)
  }

  // envelopes with their names only, nothing under them
  const bags = document.getElementById('bags'), sheets = [...document.querySelectorAll('#table .sheet')].filter(seen)
  if (key && sheet && box(key).bottom > box(sheet).bottom - 4) told.push('button: hangs out of its sheet')
  if (seen(bags)) {
    if (!rest && box(bags).height > 56) told.push(`envelopes: ${round(box(bags).height)} high`)
    for (const one of sheets) if (box(one).bottom - box(bags).top > 1) told.push(`envelopes: ${round(box(one).bottom - box(bags).top)} of ${nameOf(one)} lie under them`)
  }

  // nothing cut, nothing beside the page
  if (document.documentElement.scrollWidth > innerWidth + 1) told.push(`wide: ${document.documentElement.scrollWidth} in ${innerWidth}`)
  for (const one of all('button, label, h2, span').filter(one => seen(one) && text(one) && within(one))) {
    const at = box(one), edge = box(sheetOf(one)), style = getComputedStyle(one)
    if (one.closest('.grip') || rolls(one)) continue
    if (at.right > edge.right + 2 || at.left < edge.left - 2) told.push(`cut: "${text(one).slice(0, 24)}" stands ${round(Math.max(at.right - edge.right, edge.left - at.left))} out of its sheet`)
    else if (one.scrollWidth > one.clientWidth + 3 && one.clientWidth && style.overflowX !== 'visible' && !one.matches('.glimpse')) told.push(`cut: "${text(one).slice(0, 24)}" ${one.scrollWidth} in ${one.clientWidth}`)
  }
  for (const one of fields.filter(one => one.tagName === 'INPUT' && !one.value && one.placeholder)) {
    const pen = document.createElement('canvas').getContext('2d'), style = getComputedStyle(one)
    pen.font = style.font
    const needs = pen.measureText(one.placeholder).width, has = one.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight)
    if (needs > has + 1) told.push(`cut: "${one.placeholder}" needs ${round(needs)}, has ${round(has)}`)
  }

  // no empty half
  if (!rest) {
    const to = seen(bags) ? box(bags).top : innerHeight, low = Math.max(...sheets.map(one => box(one).bottom))
    if (innerWidth <= 1100 && to - low > innerHeight * .2) told.push(`empty: ${round(to - low)} of ${innerHeight} under the sheets`)
    if (sheet) {
      const edge = box(sheet), parts = all('button, label, textarea, input, h2, p, span, img, canvas, svg, .scene, .view, .shapes, i').filter(one => seen(one) && sheetOf(one) === sheet).map(box).filter(one => one.height < edge.height * .9).sort((a, b) => a.top - b.top)
      let reach = edge.top, gap = 0
      for (const one of parts) { gap = Math.max(gap, one.top - reach); reach = Math.max(reach, one.bottom) }
      gap = Math.max(gap, edge.bottom - reach)
      // on a phone the picture is as wide as it can be and the sheet takes what is left
      if (gap > 110 && innerWidth > 560) told.push(`empty: a gap of ${round(gap)} on the lit sheet`)
    }
  }
  return [...new Set(told)]
}
