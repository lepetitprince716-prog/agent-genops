import { languageOf } from '/underlight/fonts/speaks.js'
import { app } from '/scripts/app.js'
import { api } from '/scripts/api.js'
import { held } from './choices.js'
import { say } from './hub.js'
import { heed } from './live.js'
import { MOVES, moment } from './moment.js'
import { own } from './own.js'
import { roomFor } from './place.js'
import { turn } from './said.js'
import { h, sign } from './signs.js'
import { hostOf, isInner, markOf, named, sheets, standing } from './table.js'

const page = document.documentElement, OUTSIDE = -10, LONG = 11
/** What a sheet inside shows of its own: the way further in, and the values that reach it, to be turned where they work. */
const known = new WeakMap()
const comesIn = link => Number(link?.origin_id) === OUTSIDE

/** The control a value comes from, through as many levels as it passes. None when another sheet works it out. */
function sourceOf(graph, input) {
  const link = graph.links.get(input?.link), host = hostOf(graph)
  if (!comesIn(link) || !host) return null
  const { name } = graph.inputs[link.origin_slot] ?? {}, above = host.inputs.find(each => each.name === name)
  if (above?.link) return sourceOf(host.graph, above)
  const widget = host.widgets?.find(each => each.name === name)
  return widget ? { node: host, widget } : null
}

/** The picture that goes into this sheet from outside, as an address. */
export function givenTo(node) {
  let graph = node.graph, input = node.inputs?.find(({ type, link }) => type === 'IMAGE' && comesIn(graph.links.get(link)))
  for (let host = hostOf(graph); input && host; host = hostOf(graph)) {
    const { name } = graph.inputs[graph.links.get(input.link).origin_slot], above = host.inputs.find(each => each.name === name)
    graph = host.graph
    const from = above?.link && graph.links.get(above.link)
    if (!from) return ''
    if (comesIn(from)) {
      input = above
      continue
    }
    const gives = graph.getNodeById(from.origin_id)
    return lyingAt(gives?.widgets?.find(each => each.name === 'image')?.value ?? (gives && named(gives)))
  }
  return ''
}

/** The address of a file as ComfyUI's loaders write it. */
export function lyingAt(file) {
  const [, path, type = 'input'] = String(file ?? '').match(/^(.*?)(?: \[(\w+)\])?$/) ?? [], [filename, ...folders] = path.split('/').reverse()
  return filename ? addressOf({ filename, subfolder: folders.reverse().join('/'), type }) : ''
}

const addressOf = shown => api.apiURL(`/view?${new URLSearchParams(shown)}`)
/** The finished picture, as long as no other one is being drawn. */
export function finished() {
  const { shown } = markOf(app.canvas.graph) ?? {}
  return shown && moment().phase !== 'drawing' && (/\.(png|jpe?g|webp|gif)$/i.test(shown.filename) || MOVES.test(shown.filename)) ? addressOf(shown) : ''
}

function control({ widget }) {
  const { values, min, max, step2, getOptionLabel } = widget.options ?? {}, change = value => { turn(widget, value); show() }
  if (values) {
    const all = typeof values === 'function' ? values(widget) : values
    return h('select', { onchange: ({ target }) => change(all[target.selectedIndex]) }, ...all.map(value => h('option', { value }, getOptionLabel?.(value) ?? String(value))))
  }
  if (typeof widget.value === 'boolean') return h('input', { type: 'checkbox', onchange: ({ target }) => change(target.checked) })
  if (typeof widget.value !== 'number') return null
  return h('input', { type: 'number', min: min ?? '', max: max ?? '', step: step2 || 'any', onchange: ({ target }) => target.value !== '' && change(Math.min(max ?? Infinity, Math.max(min ?? -Infinity, Number(target.value)))) })
}

const short = value => typeof value === 'number' ? String(Number(value.toFixed(3))) : String(value)
const isWords = ({ type, value, options }) => type === 'customtext' || (typeof value === 'string' && !options?.values)

function rowsOf(node) {
  return (node.inputs ?? []).filter(({ widget, link }) => widget && link != null).flatMap(input => {
    const own = node.widgets?.find(({ name }) => name === input.widget.name), source = sourceOf(node.graph, input), shown = source?.widget ?? own
    if (!shown || shown.value === undefined || isWords(shown)) return []
    const field = source && control(source), name = input.label || input.localized_name || input.name
    return [{ source, field, own, element: h('label', {}, h('span', {}, name), field ?? (typeof shown.value === 'boolean' ? h('input', { type: 'checkbox', disabled: true }) : h('output'))) }]
  })
}

function partsOf(node) {
  if (!known.has(node)) {
    const enter = h('button', { type: 'button', className: 'ul-act ul-bare', onclick: () => app.canvas.openSubgraph(node.subgraph, node) }, sign('inside')), rows = rowsOf(node)
    known.set(node, { enter, rows, list: rows.length ? h('div', { className: 'ul-hand ul-fed' }, ...rows.map(({ element }) => element)) : null })
  }
  return known.get(node)
}

/** Inside all parts, outside those that open and on which nobody writes. */
const inFront = () => !app.canvas?.graph || (isInner(app.canvas.graph) && !('ulParts' in page.dataset)) ? [] : sheets().filter(({ node, role }) => 'ulParts' in page.dataset || (node.subgraph && role !== 'writes')).map(({ node }) => node)
function show() {
  for (const { source, own, field, element } of inFront().flatMap(node => known.get(node)?.rows ?? [])) {
    const { value } = source?.widget ?? own, place = element.lastChild
    if (place.type === 'checkbox') place.checked = value
    else if (!field) place.textContent = short(value)
    else if (document.activeElement !== field) field.value = typeof value === 'number' ? short(value) : value
    element.classList.toggle('ul-wide', String(value).length > LONG)
    place.classList.toggle('ul-mine', Boolean(source && held(source.widget.name)))
  }
}

/** The opened sheet is the ground its parts lie on. */
const ground = h('div', { className: 'ul-opened' })
function lie() {
  const { canvas, graph } = app.canvas
  if (!isInner(graph) || !page.hasAttribute('data-underlight-sheet')) return ground.remove()
  const { left, top, right, bottom } = roomFor()
  Object.assign(ground.style, { left: `${left}px`, top: `${top}px`, width: `${right - left}px`, height: `${bottom - top}px` })
  if (ground.nextSibling !== canvas) canvas.before(ground)
  // The first tab is the file, which carries what the person wrote.
  const file = document.querySelector('[data-testid=subgraph-breadcrumb] [data-breadcrumb-item] button')
  if (file) file.lang = languageOf(file.textContent)
}

standing((all, why) => {
  if (why === 'left' || !page.hasAttribute('data-underlight-sheet')) return ground.remove()
  lie()
  for (const node of inFront()) {
    if (why === 'level') known.delete(node)
    const { enter, list } = partsOf(node)
    enter.title = enter.ariaLabel = say('editor.inside')
    if (node.subgraph) own(node, 'enter', enter, { head: true })
    if (list) own(node, 'fed', list)
  }
  show()
})
heed(show)
