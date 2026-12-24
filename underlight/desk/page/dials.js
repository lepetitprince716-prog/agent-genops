import { act } from './actions.js'
import { turn } from './live.js'
import { desk, drawnFromWords, drewWith, isBroken, model, show, top, turnedSince } from './state.js'
import { known, say } from './server.js'

/** The version whose values these are. */
export const own = () => { const version = drawnFromWords(top()); return version?.card === desk.card?.id ? version : null }
const chosen = () => desk.card.models.find(other => other.id === model())

/** What can be turned: the dials of the model, and the numbers of the card itself. */
export const dials = () => [...(chosen()?.dials ?? []), ...desk.card.settings.filter(setting => setting.kind === 'number').map(setting => ({ ...setting, tested: setting.default }))]
const isFor = (setting, of = model()) => (setting.only_for ?? [of]).includes(of)
const written = () => desk.card.settings.filter(setting => isFor(setting) && (setting.kind === 'words' || setting.kind === 'choice' && !setting.stands_for))
/** What is said or chosen on a card itself, such as the title of a poster. Some of it does something only while a dial stands above a value. */
export const said = () => written().filter(setting => Object.entries(setting.above ?? {}).every(([name, least]) => valueOf(name) > least))
export const switches = () => desk.card.settings.filter(setting => setting.kind === 'switch')
export const presets = (of = model()) => desk.card.settings.filter(setting => setting.stands_for && isFor(setting, of))

const SIZE = ['width', 'height']
/** Each model has its own size for a shape, so a shape nobody set goes along to another model as that shape. */
function shapeFor(version, name) {
  if (version.choice === model() || !SIZE.includes(name) || SIZE.some(side => version.touched.includes(side))) return undefined
  const [before, now] = [version.choice, model()].map(of => presets(of).find(({ id }) => id === 'shape')?.stands_for ?? {})
  const shape = Object.keys(before).find(word => SIZE.every(side => before[word][side] === drewWith(version)[side]))
  return now[shape]?.[name]
}

/** What would be drawn with now: what the person set, else what the version on top had, else the tested value. */
export function valueOf(name) {
  if (name in desk.touched) return desk.touched[name]
  const version = own(), since = turnedSince(version)
  if (name in since) return since[name].to
  const tested = [...dials(), ...[...switches(), ...written()].map(({ id, default: tested }) => ({ id, tested }))].find(dial => dial.id === name)?.tested
  const goesAlong = version && (version.choice === model() || [...SIZE, 'seed'].includes(name))
  return (version && shapeFor(version, name)) ?? (goesAlong ? version.given_back?.[name] ?? drewWith(version)[name] : undefined) ?? tested
}

/** The word that stands for the values as they are, if one does. */
export const wordOf = preset => Object.entries(preset.stands_for).find(([, values]) => Object.entries(values).every(([name, value]) => valueOf(name) === value))?.[0]

/** The styles of the last picture on the way here that was drawn with this model. Whoever comes back to it finds them on again. */
export function stylesWith(chosen) {
  const seen = new Set()
  for (let one = own(); one && !seen.has(one.id); one = desk.sheet.versions.find(({ id }) => id === one.source)) {
    seen.add(one.id)
    if (one.card === desk.card.id && one.choice === chosen) return one.settings.styles ?? []
  }
  return []
}

/** What the person turns after an AI did is the person's from then on. */
export function notTheirs(names) {
  if (desk.tuned) desk.tuned = { ...desk.tuned, names: desk.tuned.names.filter(name => !names.includes(name)) }
}

export function set(values, model = desk.model) {
  const other = model !== desk.model
  notTheirs(Object.keys(values))
  Object.assign(desk, { touched: { ...desk.touched, ...values }, model, letGo: null, unsent: true })
  turn({ ...values, ...other && { model } })
}

const asSaid = value => Array.isArray(value) && !value.length ? undefined : JSON.stringify(value)

/** Whether something was turned that is not drawn yet. */
const undrawn = () => {
  const version = own()
  return !version || Object.keys(turnedSince(version)).length > 0 || Boolean(desk.model && desk.model !== version.choice) || Object.entries(desk.touched).some(([name, value]) => asSaid(value) !== asSaid(drewWith(version)[name]))
}

/** The person lets go of settings: what was drawn stays as it is, what was only turned goes back to it. An AI on the same sheet hears of it at once. */
export async function giveBack(names) {
  const version = top()
  desk.letGo = undrawn() ? { touched: desk.touched, model: desk.model } : null
  desk.touched = Object.fromEntries(Object.entries(desk.touched).filter(([name]) => !names.includes(name)))
  if (names.includes('model')) desk.model = ''
  const its = own(), told = its && version ? names.filter(name => its.touched.includes(name) || turnedSince(its)[name]?.held) : []
  desk.unsent = undrawn() || desk.words !== own().idea
  show()
  if (told.length) await act('give_back', { sheet: desk.sheet.id, settings: told })
}

/** What a value of the card on the table is called there. Only some are named alike on every card. */
export function nameOfDial(id) {
  const key = [`cards.dial.${id}`, ...[top()?.card, desk.card?.id].flatMap(card => [`card.${card}.knob.${id}`, `card.${card}.${id}`])].find(known)
  return key ? say(key) : ''
}

/** Whether the next picture would be another one than the one that lies here. */
export const differs = () => undrawn() || desk.words !== own()?.idea

/** The person changed their mind about letting go. */
export const takeBack = () => set(desk.letGo.touched, desk.letGo.model)

/** Turned, with the words as they were. */
export const isTurned = () => Boolean(own()) && desk.unsent && undrawn() && desk.words === own().idea

/** The pictures of a version that show several values of one setting. */
export function tried(version) {
  const pictures = (version.pieces ?? []).filter(piece => piece.kind === 'picture')
  return pictures.length > 1 && pictures.every(piece => Object.values(piece.facts).some(fact => typeof fact !== 'object')) ? pictures : []
}

/** Five pictures can only come from the words and the model of the one that lies there, or of the one that did not come. */
export const canTry = () => (top()?.state === 'done' || isBroken(top())) && Boolean(own()) && own() === top() && desk.words === own().idea && model() === own().choice
