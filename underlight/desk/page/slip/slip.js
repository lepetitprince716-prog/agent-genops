import { Marked } from './marked.js'
import { inTwo } from '../names.js'
import { slim } from '../knobs/slim.js'

const css = new URL('slip.css', import.meta.url).href, knobs = new URL('../knobs/knobs.css', import.meta.url).href, apart_css = new URL('apart.css', import.meta.url).href
const icons = {
  pencil: '<path d="M4 20l1.2-5L16 4.2a2 2 0 0 1 2.8 0l1 1a2 2 0 0 1 0 2.8L9 18.8z"/><path d="M14 6.5l3.5 3.5"/>',
  eraser: '<path d="M9 19.5l-4.7-4.7a2 2 0 0 1 0-2.8l7.7-7.7a2 2 0 0 1 2.8 0l4.9 4.9a2 2 0 0 1 0 2.8L12.5 19.5z"/><path d="M8.5 7.8l7.7 7.7M9 19.5h11"/>',
  away: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  undo: '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5.5 5.5 0 0 1 0 11h-4"/>'
}

/**
 * A slip of yellow tracing paper on a picture. Returns an element to put where the picture was.
 *
 * `say(key)` gives a text of this folder. `ways` is a promise of the models that can do it: `[{ id, name, time, fetch, denoise, stands }]`,
 * where `stands` is true for the one taken when nobody chooses, and `fetch` is the size of what has to be downloaded first. `done({ drawing, words, model, denoise })` gets a PNG as a data
 * address, solid where the person marked, what they wrote, and the model and the denoise, or nothing where they left it alone;
 * `gone` when what is marked shall only be taken away.
 * `away()` is called when they take the slip off again. `begun` holds what is not sent yet: `had` from the last time, `keep(work)` whenever it changes.
 *
 * With `apart` only the tools stay on the picture. What is written and chosen lies in a second element, `words` of the one returned,
 * for the sheet beside it; the marks are yellow and the rest of the picture goes dark.
 */
export function slip({ picture, words = '', say, ways, done, away, apart = false, begun = { had: null, keep() {} } }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <link rel="stylesheet" href="${knobs}"><link rel="stylesheet" href="${apart ? apart_css : css}">
    <form class="paper">
      <div class="tools" role="toolbar">
        ${['pencil', 'eraser', 'undo'].map(tool => `<button type="button" id="${tool}"><svg viewBox="0 0 24 24" aria-hidden="true">${icons[tool]}</svg><span></span></button>`).join('')}
        <button type="button" id="away"><svg viewBox="0 0 24 24" aria-hidden="true">${icons.away}</svg><span></span></button>
      </div>
      <div class="stage" tabindex="0" role="application">
        <img alt="" draggable="false"><canvas></canvas><p class="first" aria-hidden="true"><span></span></p>
      </div>
      <div class="line"><input id="words" autocomplete="off" maxlength="400"><button type="button" id="gone"></button><button id="done"></button></div>
      <div class="ways" role="group" hidden></div>
      <div class="turns" hidden></div>
    </form>`
  const roots = [root]
  if (apart) {
    host.words = document.createElement('div')
    const beside = host.words.attachShadow({ mode: 'open' }), form = document.createElement('form')
    form.className = 'beside'
    form.append(...['.line', '.ways', '.turns'].map(part => root.querySelector(part)))
    beside.append(...[knobs, apart_css].map(href => Object.assign(document.createElement('link'), { rel: 'stylesheet', href })), form)
    roots.push(beside)
  }
  const $$ = id => roots.flatMap(one => [...one.querySelectorAll(id)]), $ = id => $$(id)[0]
  const stage = $('.stage'), image = $('img'), canvas = $('canvas'), written = $('#words')
  for (const tool of ['pencil', 'eraser', 'undo']) $(`#${tool} span`).textContent = say(`slip.${tool}`)
  $('#away span').textContent = say('slip.away')
  const press = (id, words, way, only = '') => $(id).replaceChildren(...[['span', words], ['small', way?.fetch ? say('desk.get_first', { size: way.fetch }) : only]].map(([tag, textContent]) => Object.assign(document.createElement(tag), { textContent })))
  if (apart) stage.style.setProperty('--shape', 'var(--ratio)')
  $('.first span').textContent = say('slip.first')
  stage.setAttribute('aria-label', say('slip.stage'))
  written.placeholder = say('slip.words')
  written.setAttribute('aria-label', say('slip.words'))
  written.value = begun.had?.words ?? words

  let marked = null, tool = 'pencil', drawing = null, penSeen = false, due = 0, denoise = begun.had?.denoise ?? null, offered = [], way = begun.had?.way ?? null

  image.onload = () => {
    marked = new Marked(image.naturalWidth, image.naturalHeight)
    if (begun.had) { marked.strokes = begun.had.strokes; marked.fill() }
    if (!apart) stage.style.setProperty('--shape', image.naturalWidth / image.naturalHeight)
    new ResizeObserver(paint).observe(stage)
    refresh()
  }
  image.src = picture

  function choose(wanted) {
    tool = wanted
    for (const name of ['pencil', 'eraser']) $(`#${name}`).setAttribute('aria-pressed', name === tool)
    stage.dataset.tool = tool
  }

  function refresh() {
    $('#undo').disabled = !marked?.strokes.length
    $('#eraser').disabled = !marked?.strokes.length
    $('#done').disabled = !marked?.any || !written.value.trim()
    $('#gone').disabled = !marked?.any
    $('#gone').hidden = Boolean(written.value.trim())
    $('.first').hidden = Boolean(marked?.strokes.length)
    if (!due) due = requestAnimationFrame(() => { due = 0; paint() })
    keep()
  }

  function keep() {
    if (marked) begun.keep(marked.strokes.length || way || denoise || written.value !== words ? { strokes: marked.strokes, words: written.value, way, denoise } : null)
  }

  function paint() {
    const { width, height } = stage.getBoundingClientRect()
    if (!marked || !width) return
    canvas.width = Math.round(width * devicePixelRatio)
    canvas.height = Math.round(height * devicePixelRatio)
    const you = getComputedStyle(host).getPropertyValue('--you').trim() || '#FFD84A'
    marked.show(canvas, ...(apart ? [marked.strokes.length ? 'rgb(6 16 20 / .7)' : 'transparent', you, .009] : [you]))
  }

  const at = event => {
    const box = stage.getBoundingClientRect()
    return { x: (event.clientX - box.left) / box.width, y: (event.clientY - box.top) / box.height, press: event.pointerType === 'pen' ? event.pressure : 0.5 }
  }

  stage.onpointerdown = event => {
    if (!marked || event.button > 0 && event.button !== 5) return
    if (event.pointerType === 'pen') penSeen = true
    if (event.pointerType === 'touch' && (penSeen || drawing)) return
    stage.setPointerCapture(event.pointerId)
    drawing = { id: event.pointerId, stroke: marked.begin(event.button === 5 ? 'eraser' : tool, at(event)) }
    refresh()
  }
  stage.onpointermove = event => {
    if (drawing?.id !== event.pointerId) return
    for (const one of event.getCoalescedEvents?.().length ? event.getCoalescedEvents() : [event]) drawing.stroke.points.push(at(one))
    refresh()
  }
  stage.onpointerup = event => {
    if (drawing?.id !== event.pointerId) return
    drawing = null
    marked.end()
    refresh()
    if (event.pointerType === 'mouse' && tool === 'pencil' && !written.value) written.focus({ preventScroll: true })
  }
  stage.onpointercancel = event => {
    if (drawing?.id !== event.pointerId) return
    drawing = null
    undo()
  }
  stage.onkeydown = event => {
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key]
    if (!marked || !way && event.key !== 'Enter') return
    event.preventDefault()
    marked.box(way, event.shiftKey)
    refresh()
  }
  for (const one of roots) one.addEventListener('keydown', event => {
    if (event.key === 'Escape') away()
    if (event.key.toLowerCase() === 'z' && (event.ctrlKey || event.metaKey) && event.composedPath()[0] !== written) { event.preventDefault(); undo() }
  })

  const ruler = slim({ name: say('slip.denoise'), back: say('slip.back'), ends: [say('slip.keeps'), say('slip.new')], low: 0.3, high: 1, turned: value => { denoise = value === 1 ? null : value; keep() } })
  ruler.set(denoise ?? 1, 1)
  $('.turns').append(ruler.element)

  const taken = () => offered.find(other => other.id === way) ?? offered.find(other => other.stands)

  function showWays() {
    press('#done', say('slip.done'), taken())
    press('#gone', say('slip.gone'), [taken(), ...offered].find(other => other?.takes_away), say('slip.whole'))
    $('.ways').hidden = offered.length < 2
    $('.turns').hidden = !taken()?.denoise
    for (const button of $$('.ways button')) button.setAttribute('aria-pressed', button.value === taken()?.id)
  }

  Promise.resolve(ways).then(known => {
    offered = known ?? []
    $('.ways').setAttribute('aria-label', say('slip.ways'))
    $('.ways').replaceChildren(...offered.map(({ id, name, time }) => {
      const button = Object.assign(document.createElement('button'), { type: 'button', value: id, onclick: () => { way = id; showWays(); keep() } })
      const { wish, behind } = inTwo(name)
      button.append(...[wish, [behind, time].filter(Boolean).join('  ')].map(text => Object.assign(document.createElement('span'), { textContent: text })))
      return button
    }))
    showWays()
  })

  function undo() {
    marked?.undo()
    refresh()
  }

  $('#pencil').onclick = () => choose('pencil')
  $('#eraser').onclick = () => choose('eraser')
  $('#undo').onclick = () => { undo(); if ($('#undo').disabled) choose('pencil') }
  $('#away').onclick = () => away()
  written.oninput = refresh
  const finish = (words, given = {}) => marked?.any && words && done({ drawing: marked.drawing(), words, model: way, denoise: taken()?.denoise ? denoise : null, ...given })
  for (const form of $$('form')) form.onsubmit = event => {
    event.preventDefault()
    finish(written.value.trim())
  }
  $('#gone').onclick = () => finish(say('slip.gone'), { gone: true, denoise: null })
  choose('pencil')
  showWays()
  refresh()
  return host
}
