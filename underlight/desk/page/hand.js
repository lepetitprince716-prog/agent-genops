import { desk, nameOf, top } from './state.js'

/** The tools, by what a card takes. `desk[tool]` holds the name and the picture the tool lies on. */
export const TOOLS = { mark: 'slipOn', lamps: 'lampOn', poster: 'lettersOn', areas: 'coloursOn', places: 'partsOn', larger: 'largerOn', paper: 'paperOn', ungraded: 'gradeOn', start: 'movesOn', poses: 'rowOn', things: 'apartOn' }
const ALL = [...Object.values(TOOLS), 'savingOn', 'keepsOn']

/** The name of the tool that lies on the picture, if one does. */
export function toolOn() {
  const version = top(), here = version?.picture && nameOf(desk.sheet.id, version.id) + version.picture
  return here ? ALL.find(tool => desk[tool] === here) ?? '' : ''
}

/** Whether somebody works on the table with a tool or on the stage: nothing takes its place then. */
export const inHand = () => Boolean(toolOn() || desk.stage)

export function putAway() {
  desk.entry = ''
  for (const tool of ALL) desk[tool] = ''
}
