import { same } from './places.js'

/** The values with the ones that are really drawn with, where something else stands on the sheet. A word of a list stays: the button asks about it. */
export function drawnWith(values, knobs) {
  const all = { ...values }
  for (const { brought } of knobs) {
    for (const [name, now] of Object.entries(brought?.now ?? {})) {
      if (typeof now === 'number' && all[name] && !all[name].turned && same(all[name].value, brought.was[name])) all[name] = { ...all[name], value: now, was: now }
    }
  }
  return all
}

/** The line at a ruler that says so, until somebody turns it. */
export const broughtTo = ({ brought }, values) => brought && Object.entries(brought.now).every(([name, value]) => values[name] && !values[name].turned && same(values[name].value, value)) ? brought.say : ''

/** A word of a list that this ComfyUI does not know, while it still stands there. */
export const lacks = ({ id, brought }, values) => brought?.lacks && values[id]?.value === brought.was[id] ? brought.lacks : ''
