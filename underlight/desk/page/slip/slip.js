import { Marked } from './marked.js'

const css = new URL('slip.css', import.meta.url).href, apart_css = new URL('apart.css', import.meta.url).href
const icons = {
  pencil: '<path d="M4 20l1.2-5L16 4.2a2 2 0 0 1 2.8 0l1 1a2 2 0 0 1 0 2.8L9 18.8z"/><path d="M14 6.5l3.5 3.5"/>',
  eraser: '<path d="M9 19.5l-4.7-4.7a2 2 0 0 1 0-2.8l7.7-7.7a2 2 0 0 1 2.8 0l4.9 4.9a2 2 0 0 1 0 2.8L12.5 19.5z"/><path d="M8.5 7.8l7.7 7.7M9 19.5h11"/>',
  undo: '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5.5 5.5 0 0 1 0 11h-4"/>'
}

/**
 * A slip of yellow tracing paper on a picture. Returns an element to put where the picture was.
 *
 * `say(key)` gives a text of this folder. `ways` is a promise of the models that can do it: `[{ id, name, time, denoise, stands }]`,
 * where `stands` is true for the one taken when nobody chooses. `done({ drawing, words, model, denoise })` gets a PNG as a data
 * address, solid where the person marked, what they wrote, and the model and the denoise, or nothing where they left it alone.
 * `away()` is called when they take the slip off again.
 *
 * With `apart` only the tools stay on the picture. What is written and chosen lies in a second element, `words` of the one returned,
 * for the sheet beside it; the marks are yellow and the rest of the picture goes dark.
 */
export function slip({ picture, words = '', say, ways, done, away, apart = false }) {
  const host = document.createElement('div')
  const root = host.attachShadow({ mode: 'open' })
  root.innerHTML = `
    <link rel="stylesheet" href="${apart ? apart_css : css}">
    <form class="paper">
      <div class="tools" role="toolbar">
        ${['pencil', 'eraser', 'undo'].map(tool => `<button type="button" id="${tool}"><svg viewBox="0 0 24 24" aria-hidden="true">${icons[tool]}</svg><span></span></button>`).join('')}
        <button type="button" id="away"></button>
      </div>
      <div class="stage" tabindex="0" role="application">
        <img alt="" draggable="false"><canvas></canvas><p class="first" aria-hidden="true"><span></span></p>
      </div>
      <div class="line"><input id="words" autocomplete="off" maxlength="400"><button id="done"></button></div>
      <div class="ways" role="group" hidden></div>
      <div class="ruler" hidden><label for="denoise"></label><button type="button" id="back" disabled></button><span class="scale"><i></i><input id="denoise" type="range" min="0.3" max="1" step="0.05" value="1"><i></i></span></div>
    </form>`
  const roots = [root]
  if (apart) {
    host.words = document.createElement('div')
    const beside = host.words.attachShadow({ mode: 'open' }), form = document.createElement('form')
    form.className = 'beside'
    form.append(...['.line', '.ways', '.ruler'].map(part => root.querySelector(part)))
    beside.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href: apart_css }), form)
    roots.push(beside)
  }
  const $$ = id => roots.flatMap(one => [...one.querySelectorAll(id)]), $ = id => $$(id)[0]
  const stage = $('.stage'), image = $('img'), canvas = $('canvas'), written = $('#words')
  for (const tool of ['pencil', 'eraser', 'undo']) $(`#${tool} span`).textContent = say(`slip.${tool}`)
  const denoise = $('#denoise'), number = $('#back'), [low, high] = $$('.scale i')
  $('.ruler label').textContent = say('slip.denoise')
  low.textContent = say('slip.keeps')
  high.textContent = say('slip.new')
  number.title = say('slip.back')
  $('#away').textContent = say('slip.away')
  $('#done').textContent = say('slip.done')
  if (apart) stage.style.setProperty('--shape', 'var(--ratio)')
  $('.first span').textContent = say('slip.first')
  stage.setAttribute('aria-label', say('slip.stage'))
  written.placeholder = say('slip.words')
  written.setAttribute('aria-label', say('slip.words'))
  written.value = words

  let marked = null, tool = 'pencil', drawing = null, penSeen = false, due = 0, turned = false, offered = [], way = null

  image.onload = () => {
    marked = new Marked(image.naturalWidth, image.naturalHeight)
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
    $('.first').hidden = Boolean(marked?.strokes.length)
    if (!due) due = requestAnimationFrame(() => { due = 0; paint() })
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

  function turn(byHand) {
    turned = byHand
    number.disabled = !byHand
    denoise.style.setProperty('--now', denoise.value)
    number.textContent = (+denoise.value).toFixed(2)
  }

  const taken = () => offered.find(other => other.id === way) ?? offered.find(other => other.stands)

  function showWays() {
    $('.ways').hidden = offered.length < 2
    $('.ruler').hidden = !taken()?.denoise
    for (const button of $$('.ways button')) button.setAttribute('aria-pressed', button.value === taken()?.id)
  }

  Promise.resolve(ways).then(known => {
    offered = known ?? []
    $('.ways').setAttribute('aria-label', say('slip.ways'))
    $('.ways').replaceChildren(...offered.map(({ id, name, time }) => {
      const button = Object.assign(document.createElement('button'), { type: 'button', value: id, onclick: () => { way = id; showWays() } })
      button.append(...[name, time].map(text => Object.assign(document.createElement('span'), { textContent: text })))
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
  denoise.oninput = () => turn(true)
  number.onclick = () => { denoise.value = denoise.defaultValue; turn(false); denoise.focus() }
  written.oninput = refresh
  for (const form of $$('form')) form.onsubmit = event => {
    event.preventDefault()
    if (marked?.any && written.value.trim()) done({ drawing: marked.drawing(), words: written.value.trim(), model: way, denoise: turned && taken()?.denoise ? +denoise.value : null })
  }
  choose('pencil')
  turn(false)
  refresh()
  return host
}
