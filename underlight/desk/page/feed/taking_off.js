import { desk, show } from '../state.js'

/** One value goes back to what is usual. Of several styles only the one that was touched leaves. */
export function takeOff({ names, style }) {
  const left = (desk.touched.styles ?? []).filter(one => one.name !== style)
  const touched = Object.fromEntries(Object.entries(desk.touched).filter(([name]) => !names.includes(name)))
  if (style && left.length) touched.styles = left
  Object.assign(desk, { touched, ...names.includes('model') && { model: '' } })
  desk.unsent = Boolean(desk.words || desk.model || Object.keys(touched).length)
  show()
}
