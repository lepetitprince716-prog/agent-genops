import { act } from './actions.js'
import { ask } from './server.js'
import { desk, drawnFromWords, model, show, top } from './state.js'

const own = () => { const version = drawnFromWords(top()); return version?.card === desk.card.id ? version : null }
const chosen = () => desk.card.models.find(other => other.id === model())

/** What can be turned: the dials of the model, and the numbers of the card itself. */
export const dials = () => [...(chosen()?.dials ?? []), ...desk.card.settings.filter(setting => setting.kind === 'number').map(setting => ({ ...setting, tested: setting.default }))]
export const switches = () => desk.card.settings.filter(setting => setting.kind === 'switch')
export const presets = () => desk.card.settings.filter(setting => setting.stands_for && (setting.only_for ?? [model()]).includes(model()))

/** What would be drawn with now: what the person set, else what the version on top had, else the tested value. */
export function valueOf(name) {
  if (name in desk.touched) return desk.touched[name]
  const version = own(), tested = [...dials(), ...switches().map(({ id, default: tested }) => ({ id, tested }))].find(dial => dial.id === name)?.tested
  const goesAlong = version && (version.choice === model() || ['width', 'height'].includes(name))
  return (goesAlong ? version.given_back?.[name] ?? version.settings[name] : undefined) ?? tested
}

/** The word that stands for the values as they are, if one does. */
export const wordOf = preset => Object.entries(preset.stands_for).find(([, values]) => Object.entries(values).every(([name, value]) => valueOf(name) === value))?.[0]

export const isHeld = names => names.some(name => name in desk.touched)

export function set(values) {
  desk.touched = { ...desk.touched, ...values }
  desk.unsent = true
  show()
}

/** The person lets go of settings. An AI on the same sheet hears of it at once. */
export async function giveBack(names) {
  const version = top()
  desk.touched = Object.fromEntries(Object.entries(desk.touched).filter(([name]) => !names.includes(name)))
  if (names.includes('model')) desk.model = ''
  const told = version && version === own() ? version.touched.filter(name => names.includes(name)) : []
  desk.unsent = true
  show()
  if (told.length) await act('give_back', { sheet: desk.sheet.id, settings: told })
}

/** Turned, with the words as they were. */
export const isTurned = () => Boolean(own()) && desk.unsent && desk.words === own().idea

let asked = '', soon
/** Nothing is said about a graphics card that never ran it. */
export function takes() {
  const given = { card: desk.card.id, model: model(), settings: desk.touched, sheet: desk.sheet?.id ?? '' }
  const key = JSON.stringify([given, own()?.id, own()?.given_back, chosen()?.seconds, document.documentElement.lang])
  if (key !== asked) {
    asked = key
    clearTimeout(soon)
    soon = setTimeout(async () => {
      const { ok, result } = await ask('how_long', given)
      if (key !== asked) return
      desk.takes = ok && result.seconds ? result.time : ''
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

export const tryFive = setting => act('try_values', { setting, sheet: desk.sheet.id })
export const pickOne = (version, number) => { desk.unsent = false; return act('pick_one', { sheet: desk.sheet.id, version, number }) }
