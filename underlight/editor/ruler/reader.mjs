// Runs inside the page, before ComfyUI's own scripts. All names of the page that the ruler knows stand at the top.
export function reader() {
  const SHEET = '.lg-node[data-node-id]', PANE = '[data-testid=transform-pane]'
  const NOTICES = '[data-testid=error-overlay], .p-toast-message, .p-dialog, .underlight-slip'
  const STOCK = '[data-testid=subgraph-breadcrumb-back], [data-testid=subgraph-input-values], [data-testid=subgraph-output-ports], [data-testid=subgraph-enter-button]'
  // Paper that waits for a picture counts as a picture when it carries this mark.
  const PICTURES = 'img, video, canvas, [data-underlight-picture]'
  const SMALLEST_PICTURE = 48, QUIET = 1000

  // A line keeps its shape only as a Path2D, and a Path2D cannot be read back. So what goes in is written down.
  const Stock = window.Path2D
  window.Path2D = class extends Stock {
    constructor(from) {
      super(from)
      this.said = typeof from === 'string' ? from : from?.said ?? ''
    }
    moveTo(...at) { this.said += `M${at}`; super.moveTo(...at) }
    lineTo(...at) { this.said += `L${at}`; super.lineTo(...at) }
    bezierCurveTo(...at) { this.said += `C${at}`; super.bezierCurveTo(...at) }
    quadraticCurveTo(...at) { this.said += `Q${at}`; super.quadraticCurveTo(...at) }
  }

  const all = (what, from = document) => [...from.querySelectorAll(what)]
  const seen = element => element.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && element.getBoundingClientRect().width > 0
  const frame = milliseconds => new Promise(done => setTimeout(() => requestAnimationFrame(done), milliseconds))
  const corners = ({ left, top, right, bottom }) => [left, top, right, bottom]
  const cut = (one, other) => [Math.max(one[0], other[0]), Math.max(one[1], other[1]), Math.min(one[2], other[2]), Math.min(one[3], other[3])]
  const empty = box => box[2] - box[0] < 1 || box[3] - box[1] < 1
  const sheets = () => all(SHEET).filter(seen)

  let before = '', moved = 0
  const watch = () => {
    const view = window.app?.canvas?.ds
    const now = view ? [view.scale, ...view.offset, app.canvas.graph?.id, ...all(`${SHEET}, [data-subgraph-io-panel], ${PANE} img`).flatMap(one => [...corners(one.getBoundingClientRect()), one.naturalWidth])].join() : ''
    if (now !== before) [before, moved] = [now, performance.now()]
    requestAnimationFrame(watch)
  }
  requestAnimationFrame(watch)
  async function still() {
    const began = performance.now()
    for (;;) {
      await frame(50)
      const now = performance.now()
      if (now - Math.max(moved, began) > QUIET) return moved
      if (now - began > 30000) throw new Error('the page did not come to rest within 30 seconds')
    }
  }

  const brush = document.createElement('canvas').getContext('2d', { willReadFrequently: true })
  const known = new Map()
  /** Any CSS colour as [red, green, blue, how solid]. */
  function colour(css) {
    if (!known.has(css)) {
      brush.clearRect(0, 0, 1, 1)
      brush.fillStyle = css
      brush.fillRect(0, 0, 1, 1)
      const [red, green, blue, solid] = brush.getImageData(0, 0, 1, 1).data
      known.set(css, [red, green, blue, solid / 255])
    }
    return known.get(css)
  }
  const isRed = css => (([red, green, blue, solid]) => solid > 0.3 && red > 150 && red > green * 1.3 && red > blue * 1.3)(colour(css))
  const shadows = css => css.match(/(rgba?|oklab|oklch|color|lab|lch)\([^)]*\)( -?[\d.]+px){4}/g) ?? []
  function hasRedFrame(sheet) {
    return [sheet, ...all('*', sheet)].filter(seen).some(one => {
      const style = getComputedStyle(one), box = one.getBoundingClientRect()
      const ring = shadows(style.boxShadow).some(each => parseFloat(each.split('px').at(-2)) > 0 && isRed(each.slice(0, each.indexOf(')') + 1)))
      const edge = (parseFloat(style.borderTopWidth) > 0 && style.borderTopStyle !== 'none' && isRed(style.borderTopColor)) || (style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) > 0 && isRed(style.outlineColor))
      return (ring || edge || isRed(style.backgroundColor)) && box.width > sheet.getBoundingClientRect().width / 2
    })
  }

  const place = () => {
    const { ds, canvas } = app.canvas, { left, top } = canvas.getBoundingClientRect()
    return ([x0, y0, x1, y1]) => [(x0 - left) / ds.scale - ds.offset[0], (y0 - top) / ds.scale - ds.offset[1], (x1 - left) / ds.scale - ds.offset[0], (y1 - top) / ds.scale - ds.offset[1]]
  }

  /** The picture itself, without the empty bands beside it. */
  function pictureBox(one) {
    const box = corners(one.getBoundingClientRect()), wide = one.naturalWidth ?? one.videoWidth, high = one.naturalHeight ?? one.videoHeight
    if (one.matches('img, video') && !wide) return [0, 0, 0, 0]
    if (!wide || getComputedStyle(one).objectFit !== 'contain') return box
    const by = Math.min((box[2] - box[0]) / wide, (box[3] - box[1]) / high), x = (box[0] + box[2]) / 2, y = (box[1] + box[3]) / 2
    return [x - wide * by / 2, y - high * by / 2, x + wide * by / 2, y + high * by / 2]
  }

  /** What a person would find instead of this sheet, looked up at 100 places of it. */
  function hiddenBy(sheet) {
    const box = corners(sheet.getBoundingClientRect()), by = new Map()
    for (let step = 0; step < 100; step++) {
      const x = box[0] + 3 + (box[2] - box[0] - 6) * (step % 10) / 9, y = box[1] + 3 + (box[3] - box[1] - 6) * Math.floor(step / 10) / 9
      const top = document.elementFromPoint(x, y)
      if (top?.closest(`${SHEET}, ${PANE}, #graph-canvas`)) continue
      const name = top ? top.closest('[data-testid]')?.dataset.testid ?? top.className?.split?.(' ')[0] ?? top.tagName : 'the edge of the window'
      by.set(name, (by.get(name) ?? 0) + 1)
    }
    return [...by].map(([name, share]) => `${share} % ${name}`).join(', ')
  }

  let words = []
  /** Every text on the sheets that is not cut away, with the part of it one can see. */
  function readTexts() {
    words = []
    const pane = document.querySelector(PANE), walk = document.createTreeWalker(pane, NodeFilter.SHOW_TEXT)
    const add = (element, text, where, style = getComputedStyle(element)) => text.trim() && seen(element) && words.push({ element, text: text.trim().replace(/\s+/g, ' ').slice(0, 40), where, style, shot: null })
    while (walk.nextNode()) {
      const text = walk.currentNode, element = text.parentElement
      if (element.closest('style, script, textarea, option')) continue
      const range = document.createRange()
      range.selectNodeContents(text)
      add(element, text.data, range)
    }
    for (const field of all('input, textarea', pane)) {
      if (['checkbox', 'radio', 'range', 'file', 'hidden', 'color'].includes(field.type)) continue
      field.value ? add(field, field.value, field) : add(field, field.placeholder ?? '', field, getComputedStyle(field, '::placeholder'))
    }
    words = words.filter(word => !empty(word.box = visible(word)) && word.style.fontSize)
    for (const word of words) {
      const { element, style } = word
      let solid = colour(style.color)[3] * (style.opacity === '' ? 1 : parseFloat(style.opacity)), whole = element
      for (let one = style === getComputedStyle(element) ? element.parentElement : element; one; one = one.parentElement) {
        if (one !== element) solid *= parseFloat(getComputedStyle(one).opacity)
        if (one.offsetWidth && !whole.offsetWidth) whole = one
      }
      const zoom = whole.offsetWidth ? whole.getBoundingClientRect().width / whole.offsetWidth : app.canvas.ds.scale
      Object.assign(word, { px: parseFloat(style.fontSize) * zoom, ink: [...colour(style.color).slice(0, 3), solid] })
    }
    look(0)
  }
  function visible({ element, where }) {
    let box = corners(where.getBoundingClientRect())
    for (let one = element; one && !one.matches(PANE); one = one.parentElement) {
      const { overflowX, overflowY } = getComputedStyle(one), edge = corners(one.getBoundingClientRect())
      if (overflowX !== 'visible' || overflowY !== 'visible') box = cut(box, edge)
    }
    return box
  }
  function look(shot) {
    const window_ = [0, 0, innerWidth, innerHeight]
    for (const word of words) {
      if (word.shot !== null) continue
      const box = visible(word), inWindow = cut(box, window_)
      if (empty(box) || inWindow.some((side, index) => Math.abs(side - box[index]) > 1)) continue
      const home = word.element.closest(`${SHEET}, [data-subgraph-io-panel]`) ?? word.element
      const clear = [0.1, 0.5, 0.9].every(share => {
        const top = document.elementFromPoint(box[0] + (box[2] - box[0]) * share, (box[1] + box[3]) / 2)
        return top && (home.contains(top) || top.contains(home))
      })
      if (clear) Object.assign(word, { shot, screen: box })
    }
  }

  function view(scale, offset) {
    const { ds } = app.canvas
    ds.scale = scale
    ds.offset = offset
    app.canvas.setDirty(true, true)
  }
  let home = null
  const above = []

  window.ruler = {
    still,
    level() {
      const { ds } = app.canvas, toSheet = place()
      home = [ds.scale, [...ds.offset]]
      readTexts()
      return {
        zoom: ds.scale,
        sheets: sheets().map(sheet => {
          const node = app.canvas.graph.getNodeById(sheet.dataset.nodeId)
          const pictures = all(PICTURES, sheet).filter(seen).map(pictureBox).map(toSheet).filter(box => Math.min(box[2] - box[0], box[3] - box[1]) >= SMALLEST_PICTURE)
          return { id: sheet.dataset.nodeId, title: node?.title ?? '', type: node?.type ?? '', box: toSheet(corners(sheet.getBoundingClientRect())), pictures, hidden: hiddenBy(sheet) }
        }),
        red: sheets().filter(hasRedFrame).map(sheet => app.canvas.graph.getNodeById(sheet.dataset.nodeId)?.title ?? sheet.dataset.nodeId),
        notices: all(NOTICES).filter(seen).map(one => one.innerText.replace(/\s+/g, ' ').slice(0, 120)),
        stock: all(STOCK).filter(seen).map(one => one.dataset.testid),
      }
    },
    /** Moves the view to a word nobody has seen yet. False when there is none left, or when moving no longer helps. */
    async bring(shot) {
      const next = words.find(word => word.shot === null && !word.tried)
      if (!next) return false
      next.tried = true
      const box = visible(next), { ds } = app.canvas
      view(ds.scale, [ds.offset[0] + (innerWidth / 2 - (box[0] + box[2]) / 2) / ds.scale, ds.offset[1] + (innerHeight / 2 - (box[1] + box[3]) / 2) / ds.scale])
      await frame(300)
      look(shot)
      return true
    },
    done() {
      view(...home)
      return words.map(({ text, px, ink, shot, screen }) => ({ text, px, ink, shot, screen }))
    },
    /** ComfyUI draws only the lines in view, so the view goes far enough back for all of them and returns. */
    async lines() {
      const { graph, canvas } = app.canvas, boxes = [...graph._nodes, graph.inputNode, graph.outputNode].filter(Boolean)
      const [left, top] = [0, 1].map(side => Math.min(...boxes.map(({ pos }) => pos[side])) - 300)
      const [right, bottom] = [0, 1].map(side => Math.max(...boxes.map(({ pos, size }) => pos[side] + size[side])) + 300)
      const drawn = [...graph.links.values(), ...(graph.reroutes?.values() ?? [])]
      const frame_ = canvas.getBoundingClientRect()
      for (const one of drawn) one.path = undefined
      view(Math.min(frame_.width / (right - left), frame_.height / (bottom - top), home[0]), [-left, -top])
      await frame(400)
      const line = document.createElementNS('http://www.w3.org/2000/svg', 'path')
      const found = drawn.filter(one => one.path?.said).map(one => {
        line.setAttribute('d', one.path.said)
        const long = line.getTotalLength(), steps = Math.max(2, Math.min(200, Math.ceil(long / 8)))
        return { id: one.origin_id === undefined ? `bend ${one.id}` : `${one.origin_id} to ${one.target_id}`, points: Array.from({ length: steps + 1 }, (_, step) => line.getPointAtLength(long * step / steps)).map(({ x, y }) => [x, y]) }
      })
      view(...home)
      await frame(200)
      return found
    },
    hosts: () => app.canvas.graph._nodes.filter(node => node.subgraph).map(({ id, title }) => ({ id, title })),
    enter(id, seen) {
      const node = app.canvas.graph.getNodeById(id)
      if (seen.includes(node.subgraph.id)) return null
      above.push(app.canvas.graph)
      app.canvas.openSubgraph(node.subgraph, node)
      return node.subgraph.id
    },
    leave: () => app.canvas.setGraph(above.pop()),
    /** Puts a picture on every sheet that shows a result, as after a run. */
    finish() {
      for (const node of app.graph._nodes) if (/^(Save|Preview)(Image|Video|Animated|WEBM)/.test(node.type)) app.nodeOutputs[node.id] = { images: [{ filename: 'finished.png', subfolder: '', type: 'output' }] }
    },
  }
}
