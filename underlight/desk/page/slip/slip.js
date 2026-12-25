import { Marked } from './marked.js'
import { named } from '../names.js'
import { slim } from '../knobs/slim.js'
import { composes, h } from '../dom.js'
import { choice, look, penned, written as asWritten } from '../tool/tool.js'
import { wrongHand } from './hand.js'

const css = new URL('apart.css', import.meta.url).href, knobs = new URL('../knobs/knobs.css', import.meta.url).href
const icons = {
  pencil: '<path d="M4 20l1.2-5L16 4.2a2 2 0 0 1 2.8 0l1 1a2 2 0 0 1 0 2.8L9 18.8z"/><path d="M14 6.5l3.5 3.5"/>',
  eraser: '<path d="M9 19.5l-4.7-4.7a2 2 0 0 1 0-2.8l7.7-7.7a2 2 0 0 1 2.8 0l4.9 4.9a2 2 0 0 1 0 2.8L12.5 19.5z"/><path d="M8.5 7.8l7.7 7.7M9 19.5h11"/>',
  undo: '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5.5 5.5 0 0 1 0 11h-4"/>'
}

/**
 * Tracing paper on a picture. Returns an element to put where the picture was, and as its `words` a second one for the sheet beside it: what is written and chosen, and the button.
 * The marks are yellow and the rest of the picture goes dark.
 *
 * `say(key)` gives a text of this folder. `ways` is a promise of the models that can do it: `[{ id, name, time, fetch, denoise, stands }]`,
 * where `stands` is true for the one taken when nobody chooses, and `fetch` is the size of what has to be downloaded first. `done({ drawing, words, model, denoise })` gets a PNG as a data
 * address, solid where the person marked, what they wrote, and the model and the denoise, or nothing where they left it alone;
 * `gone` when what is marked shall only be taken away.
 * `away()` is called for Escape; the sheet beside it has the way out in its first line. `begun` holds what is not sent yet: `had` from the last time, `keep(work)` whenever it changes.
 */
export function slip({ picture, words = '', say, ways, done, away, begun = { had: null, keep() {} } }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    ${look}<link rel="stylesheet" href="${css}">
    <div class="tools" role="toolbar"></div>
    <div class="stage" tabindex="0" role="application">
      <img alt="" draggable="false"><canvas></canvas><p class="first" aria-hidden="true"><span></span></p>
    </div>`
  const sign = tool => document.createRange().createContextualFragment(`<svg viewBox="0 0 24 24" aria-hidden="true">${icons[tool]}</svg>`)
  root.querySelector('.tools').append(...['pencil', 'eraser'].map(tool => choice(say(`slip.${tool}`), { id: tool, onclick: () => choose(tool) }, sign(tool))), h('button', { type: 'button', id: 'undo', class: 'act' }, sign('undo'), h('span', {}, say('slip.undo'))))
  host.words = document.createElement('div')
  const beside = host.words.attachShadow({ mode: 'open' })
  beside.innerHTML = `
    ${look}<link rel="stylesheet" href="${knobs}"><link rel="stylesheet" href="${css}">
    <form class="beside">
      <label class="slip"><textarea id="words" rows="1" maxlength="400"></textarea></label>
      <slot name="given"></slot>
      <p class="know" role="status"></p>
      <div class="several" role="group" hidden></div>
      <div class="turns" hidden></div>
      <div class="foot"><button type="button" id="gone" class="key low"></button><button id="done" class="key"></button></div>
    </form>`
  const roots = [root, beside]
  for (const one of roots) penned(one)
  const $$ = id => roots.flatMap(one => [...one.querySelectorAll(id)]), $ = id => $$(id)[0]
  const stage = $('.stage'), image = $('img'), canvas = $('canvas'), written = $('#words')
  const press = (id, words, way, only = '') => $(id).replaceChildren(...[['span', words], ['small', way?.fetch ? say('desk.get_first', { size: way.fetch }) : only]].map(([tag, textContent]) => Object.assign(document.createElement(tag), { textContent })))
  $('.first span').textContent = say('slip.first')
  stage.setAttribute('aria-label', say('slip.stage'))
  written.placeholder = say('slip.words')
  written.setAttribute('aria-label', say('slip.words'))
  asWritten(written)
  written.value = begun.had?.words ?? words

  let marked = null, tool = 'pencil', drawing = null, penSeen = false, due = 0, denoise = begun.had?.denoise ?? null, offered = [], way = begun.had?.way ?? null

  image.onload = () => {
    marked = new Marked(image.naturalWidth, image.naturalHeight)
    if (begun.had) { marked.strokes = begun.had.strokes; marked.fill() }
    stage.style.setProperty('--shape', image.naturalWidth / image.naturalHeight)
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
    $('.slip').classList.toggle('empty', !written.value)
    $('.know').textContent = wrongHand(written.value) ? say('slip.hand') : ''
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
    marked.show(canvas, marked.strokes.length ? 'rgb(6 16 20 / .7)' : 'transparent', you, .009)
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
    $('.several').hidden = offered.length < 2
    $('.turns').hidden = !taken()?.denoise
    for (const button of $$('.several button')) {
      button.setAttribute('aria-pressed', button.value === taken()?.id)
      button.classList.toggle('yours', Boolean(way))
    }
  }

  Promise.resolve(ways).then(known => {
    offered = known ?? []
    $('.several').setAttribute('aria-label', say('slip.ways'))
    $('.several').replaceChildren(...offered.map(({ id, name, good_for, time }) => choice([...named(name), time && h('small', {}, time), named('', good_for)[2]], { value: id, onclick: () => { way = id; showWays(); keep() } })))
    showWays()
  })

  function undo() {
    marked?.undo()
    refresh()
  }

  $('#undo').onclick = () => { undo(); if ($('#undo').disabled) choose('pencil') }
  written.oninput = refresh
  written.onkeydown = event => { if (event.key === 'Enter' && !event.shiftKey && !composes(event)) { event.preventDefault(); $('form').requestSubmit() } }
  const finish = (words, given = {}) => marked?.any && words && done({ drawing: marked.drawing(), words, model: way, denoise: taken()?.denoise ? denoise : null, ...given })
  $('form').onsubmit = event => {
    event.preventDefault()
    finish(written.value.trim())
  }
  $('#gone').onclick = () => finish(say('slip.gone'), { gone: true, denoise: null })
  choose('pencil')
  showWays()
  refresh()
  return host
}
