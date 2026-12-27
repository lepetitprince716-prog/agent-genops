import { act, lift, putOnTop } from './actions.js'
import { picturesOf } from './brothers.js'
import { desk } from './state.js'

/** One picture out of several becomes a version of its own before something is made of it, and only once. Says whether it lies there. */
export async function alone(version, number) {
  if (picturesOf(version).length < 2) return true
  const sheet = desk.sheet
  if (!sheet) return false
  const { file } = picturesOf(version)[number - 1], lies = sheet.versions.find(other => other.source === version.id && other.picture === file && other.state === 'done')
  if (lies) await putOnTop(lies.id)
  else if (await act('pick_one', { sheet: sheet.id, version: version.id, number }) && desk.sheet?.id === sheet.id) await lift(sheet.id, { stay: true })
  else return false
  return true
}
