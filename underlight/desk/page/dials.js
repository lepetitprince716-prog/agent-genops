import { act } from './actions.js'
import { turn } from './live.js'
import { $ } from './dom.js'
import { ask } from './server.js'
import { desk, drawnFromWords, model, show, top, turnedSince } from './state.js'

const own = () => { const version = drawnFromWords(top()); return version?.card === desk.card.id ? version : null }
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
  const shape = Object.keys(before).find(word => SIZE.every(side => before[word][side] === version.settings[side]))
  return now[shape]?.[name]
}

/** What would be drawn with now: what the person set, else what the version on top had, else the tested value. */
export function valueOf(name) {
  if (name in desk.touched) return desk.touched[name]
  const version = own(), since = turnedSince(version)
  if (name in since) return since[name].to
  const tested = [...dials(), ...[...switches(), ...written()].map(({ id, default: tested }) => ({ id, tested }))].find(dial => dial.id === name)?.tested
  const goesAlong = version && (version.choice === model() || [...SIZE, 'seed'].includes(name))
  return (version && shapeFor(version, name)) ?? (goesAlong ? version.given_back?.[name] ?? version.settings[name] : undefined) ?? tested
}

/** The word that stands for the values as they are, if one does. */
export const wordOf = preset => Object.entries(preset.stands_for).find(([, values]) => Object.entries(values).every(([name, value]) => valueOf(name) === value))?.[0]

export const isHeld = names => names.some(name => name in desk.touched)

export function set(values, model = desk.model) {
  const other = model !== desk.model
  Object.assign(desk, { touched: { ...desk.touched, ...values }, model, brought: {}, letGo: null, unsent: true })
  turn({ ...values, ...other && { model } })
}

/** A number typed by hand. One the model cannot draw with comes to the nearest it can, and its row then says what it can. */
export function typed(dial, value) {
  const nearest = fitted(dial, value)
  Object.assign(desk, { touched: { ...desk.touched, [dial.id]: nearest }, brought: nearest === value ? {} : { [dial.id]: true }, letGo: null, unsent: true })
  turn({ [dial.id]: nearest })
  // the key or the press that ended the typing goes on to the next place first
  setTimeout(show)
  return nearest
}

const fitted = (dial, value) => Number((dial.low + Math.round((Math.min(Math.max(value, dial.low), dial.high) - dial.low) / dial.step) * dial.step).toFixed(4))

/** Whether something was turned that is not drawn yet. */
const undrawn = () => {
  const version = own()
  return !version || Object.keys(turnedSince(version)).length > 0 || Boolean(desk.model && desk.model !== version.choice) || Object.entries(desk.touched).some(([name, value]) => JSON.stringify(value) !== JSON.stringify(version.settings[name]))
}

/** The person lets go of settings: what was drawn stays as it is, what was only turned goes back to it. An AI on the same sheet hears of it at once. */
export async function giveBack(names) {
  const version = top()
  desk.letGo = undrawn() ? { touched: desk.touched, model: desk.model } : null
  desk.brought = {}
  desk.touched = Object.fromEntries(Object.entries(desk.touched).filter(([name]) => !names.includes(name)))
  if (names.includes('model')) desk.model = ''
  const its = own(), told = its && version ? names.filter(name => its.touched.includes(name) || turnedSince(its)[name]?.held) : []
  desk.unsent = undrawn() || desk.words !== own().idea
  show()
  if (told.length) await act('give_back', { sheet: desk.sheet.id, settings: told })
}

/** The person changed their mind about letting go. */
export const takeBack = () => set(desk.letGo.touched, desk.letGo.model)

/** Turned, with the words as they were. */
export const isTurned = () => Boolean(own()) && desk.unsent && undrawn() && desk.words === own().idea

let asked = '', soon
/** Nothing is said about a graphics card that never ran it. */
export function takes() {
  const given = { card: desk.card.id, model: model(), settings: desk.touched, sheet: desk.sheet?.id ?? '' }
  const key = JSON.stringify([given, own()?.id, own()?.given_back, turnedSince(own()), chosen()?.seconds, document.documentElement.lang])
  if (key !== asked) {
    asked = key
    clearTimeout(soon)
    soon = setTimeout(async () => {
      const { ok, result } = await ask('how_long', given)
      if (key !== asked) return
      desk.takes = ok && result.seconds ? result.time : ''
      Object.assign(desk, { quick: ok && result.quick, atOnce: ok && result.at_once })
      show()
    }, 120)
  }
  return desk.takes
}

/** The pictures of a version that show several values of one setting. */
export function tried(version) {
  const pictures = (version.pieces ?? []).filter(piece => piece.kind === 'picture')
  return pictures.length > 1 && pictures.every(piece => Object.values(piece.facts).some(fact => typeof fact !== 'object')) ? pictures : []
}

/** Five pictures can only come from the words and the model of the one that lies there. */
export const canTry = () => top()?.state === 'done' && Boolean(own()) && own() === top() && desk.words === own().idea && model() === own().choice

export async function tryFive(setting) {
  const drawn = await act('try_five', { setting, sheet: desk.sheet.id, settings: desk.touched, model: desk.model })
  if (!drawn) return
  desk.unsent = false
  $('table').scrollIntoView({ block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
}
export const pickOne = (version, number) => { desk.unsent = false; return act('pick_one', { sheet: desk.sheet.id, version, number }) }
