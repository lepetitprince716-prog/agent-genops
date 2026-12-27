import { plain, worded } from './places.js'
import { button, el } from './ruler.js'
import { differentIn } from './several.js'

/** What was different, in words: `LoRA 1.20`, `CFG 3.0`. */
export function different(door) {
  const { say } = door, was = door.before()?.was ?? {}, knobs = door.knobs()?.knobs ?? [], now = door.values()
  const said = []
  for (const list of new Set(knobs.map(knob => knob.of))) {
    if (list && list in was) said.push(...differentIn(door.knobs(), list, was[list], now[list]?.was, {
      whole: (name, there) => `${name} ${say(there ? 'knobs.on' : 'knobs.off')}`, value: (name, knob, value) => `${name} ${knob.name} ${worded(knob, value)}`
    }))
  }
  for (const knob of knobs.filter(knob => !knob.of)) {
    if (knob.id === 'size' && ('width' in was || 'height' in was)) said.push(`${knob.name} ${['width', 'height'].map(side => was[side] ?? now[side]?.was).join(' × ')}`)
    else if (knob.style) {
      const its = was.styles?.find(style => style.name === knob.style), drawn = now.styles?.was?.find(style => style.name === knob.style)
      if ('styles' in was && its?.strength !== drawn?.strength) said.push(`${knob.name} ${its ? worded(knob, its.strength) : say('knobs.off')}`)
    } else if (knob.id === 'seed' && 'seed' in was) said.push(say('knobs.seed_before', { value: worded(knob, was.seed) }))
    else if (knob.id in was) said.push(`${knob.name} ${knob.kind === 'switch' ? say(was[knob.id] ? 'knobs.on' : 'knobs.off') : knob.kind === 'number' ? worded(knob, was[knob.id]) : knob.words?.[was[knob.id]] ?? plain(was[knob.id])}`)
  }
  if ('styles' in was && !knobs.some(knob => knob.style)) said.push(`LoRA ${(was.styles ?? []).map(style => worded({ step: .05 }, style.strength)).join(', ')}`)
  if ('idea' in was) said.push(say('knobs.other_words'))
  return said
}

/** The picture before, beside or under the new one. While it is held it lies on top; a touch on what was different brings it back for good. */
export function pair(door) {
  const picture = el('img'), says = el('span', 'knob-pair-name'), back = button('knob-pair-back', () => door.putBefore())
  const hold = el('div', 'knob-pair-hold', picture, says), element = el('div', 'knob-pair', hold, back)
  Object.assign(hold, { tabIndex: 0, role: 'button' })
  picture.alt = ''
  picture.draggable = false
  let lifted = false
  const lift = on => {
    if (on === lifted || on && !door.before()) return
    lifted = on
    element.classList.toggle('knob-lifted', on)
    door.holdBefore(on)
  }
  hold.addEventListener('pointerdown', event => { if (!event.button) event.preventDefault(), event.stopPropagation(), hold.setPointerCapture(event.pointerId), lift(true) })
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) hold.addEventListener(event, () => lift(false))
  hold.addEventListener('contextmenu', event => event.preventDefault())
  hold.addEventListener('keydown', event => { if (event.key === ' ' || event.key === 'Enter') event.preventDefault(), event.stopPropagation(), lift(true) })
  hold.addEventListener('keyup', () => lift(false))
  door.heed(() => {
    const its = door.before(), before = its?.alone ? null : its
    element.classList.toggle('knob-bare', !before)
    says.textContent = door.say('knobs.compare')
    hold.ariaLabel = door.say('knobs.compare')
    if (!before) return void (back.textContent = '')
    if (picture.getAttribute('src') !== before.picture) picture.src = before.picture
    back.textContent = different(door).join('  ')
    back.title = door.say('knobs.back')
  })
  return element
}
