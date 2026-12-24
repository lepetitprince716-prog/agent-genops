import { app } from '/scripts/app.js'
import { current, facts } from './sheet.js'
import { front, sheets } from './table.js'

const TYPED = ['number', 'combo', 'toggle', 'text', 'string', 'customtext'], OURS = /^underlight|^filename_prefix$/
const out = new WeakSet()
export const isLaidOut = widget => out.has(widget)

/** The name the recipe has for a field. A closed card names its fields so itself. */
const boundTo = (node, name) => node.subgraph ? name : Object.entries(current().recipe?.bind ?? {}).find(([, places]) => places.includes(`${node.properties.underlight}.${name}`))?.[0]

/** The fields that are no setting of the card: what it fills in by itself, and what its nodes have besides. They wait under the other settings.
 *  `written` names the long fields a person writes in besides the prompt. */
export function aside(written) {
  const taken = facts()?.taken
  if (!taken || app.canvas.graph !== front()) return []
  return sheets().filter(({ node, role }) => role !== 'given' && node.properties?.underlight).flatMap(({ node }) => (node.widgets ?? []).filter(({ name, type }) => {
    if (!TYPED.includes(type) || OURS.test(name)) return false
    const bound = boundTo(node, name)
    if (!bound) return !node.subgraph
    return taken.includes(bound) || (type === 'customtext' && bound !== 'prompt' && !written.includes(bound))
  }).map(widget => ({ node, widget, isOut: isLaidOut(widget) })))
}

/** A value that comes from another sheet is turned there. */
export const fed = ({ node, role }) => role === 'given' ? [] : (node.inputs ?? []).filter(({ widget, link }) => widget && link != null).map(({ widget }) => [node.id, widget.name])

/** Lay one of them on its sheet, or put it away again. */
export function layOutField(node, widget) {
  if (out.delete(widget)) return
  out.add(widget)
  if (widget.options?.advanced) node.showAdvanced = true
}
