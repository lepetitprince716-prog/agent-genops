import { h } from '../dom.js'
import { Marked } from '../slip/marked.js'

/** A place is circled on the picture itself. `drawn` hears of it after every stroke. */
export function circling(width, height, drawn) {
  const marked = new Marked(width, height), canvas = h('canvas', { class: 'circling-on', tabindex: '0', role: 'application' })
  let drawing = null

  function paint() {
    const box = canvas.getBoundingClientRect()
    if (!box.width) return
    Object.assign(canvas, { width: Math.round(box.width * devicePixelRatio), height: Math.round(box.height * devicePixelRatio) })
    marked.show(canvas, marked.strokes.length ? 'rgb(6 16 20 / .55)' : 'transparent', getComputedStyle(canvas).getPropertyValue('--you').trim() || '#FFD84A', .008)
  }
  const at = event => {
    const box = canvas.getBoundingClientRect()
    return { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height, press: event.pointerType === 'pen' ? event.pressure : .5 }
  }
  const tell = () => { paint(); drawn(marked.any ? marked.drawing() : '') }
  canvas.onpointerdown = event => {
    if (event.button || drawing) return
    event.preventDefault()
    canvas.setPointerCapture(event.pointerId)
    drawing = { id: event.pointerId, stroke: marked.begin('pencil', at(event)) }
    paint()
  }
  canvas.onpointermove = event => {
    if (drawing?.id !== event.pointerId) return
    for (const one of event.getCoalescedEvents?.().length ? event.getCoalescedEvents() : [event]) drawing.stroke.points.push(at(one))
    paint()
  }
  canvas.onpointerup = canvas.onpointercancel = event => {
    if (drawing?.id !== event.pointerId) return
    drawing = null
    marked.end()
    tell()
  }
  canvas.onkeydown = event => {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!way && event.key !== 'Enter') return
    event.preventDefault()
    marked.box(way, event.shiftKey)
    tell()
  }
  new ResizeObserver(paint).observe(canvas)
  return { element: canvas, undo() { marked.undo(); tell() }, get any() { return marked.any } }
}
