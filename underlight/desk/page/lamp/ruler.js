/**
 * One value on a short pencil line: drag, wheel, arrow keys, or type the number. A double click goes back to the quiet dot.
 * `ends` are the words at both sides. `turned(value)` follows the hand; `set(value)` puts it there from outside.
 */
export function ruler({ name, ends, low, high, start, turned }) {
  const element = document.createElement('div')
  element.className = 'ruler'
  element.innerHTML = '<span class="end"></span><span class="track" role="slider" tabindex="0"><i class="dot"></i><i class="way"></i><i class="knob"></i></span><span class="end"></span><input inputmode="decimal" autocomplete="off">'
  const [left, track, right, number] = element.children
  ;[left.textContent, right.textContent] = ends
  track.setAttribute('aria-label', name)
  track.setAttribute('aria-valuemin', low)
  track.setAttribute('aria-valuemax', high)
  number.setAttribute('aria-label', name)
  const share = value => (value - low) / (high - low)
  track.style.setProperty('--dot', share(start))
  track.style.setProperty('--from', share(low < 0 ? 0 : low))
  let now = start

  function set(value) {
    now = Math.round(Math.min(high, Math.max(low, value)) * 100) / 100 || 0
    track.style.setProperty('--at', share(now))
    track.style.setProperty('--begin', Math.min(share(now), share(low < 0 ? 0 : low)))
    track.style.setProperty('--long', Math.abs(share(now) - share(low < 0 ? 0 : low)))
    track.setAttribute('aria-valuenow', now)
    track.setAttribute('aria-valuetext', `${now} (${ends[now < (low + high) / 2 ? 0 : 1]})`)
    if (document.activeElement !== number && element.getRootNode().activeElement !== number) number.value = now.toFixed(2)
  }

  function turn(value) {
    const before = now
    set(value)
    if (now !== before) turned(now)
  }

  const under = event => {
    const box = track.getBoundingClientRect()
    return low + (event.clientX - box.left) / box.width * (high - low)
  }
  track.onpointerdown = event => {
    if (event.button) return
    track.setPointerCapture(event.pointerId)
    turn(under(event))
  }
  track.onpointermove = event => { if (track.hasPointerCapture(event.pointerId)) turn(under(event)) }
  element.ondblclick = event => { if (event.target !== number) turn(start) }
  element.addEventListener('wheel', event => {
    event.preventDefault()
    turn(now - Math.sign(event.deltaY || event.deltaX) * (high - low) * 0.02)
  }, { passive: false })
  track.onkeydown = event => {
    const step = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, PageUp: 5, PageDown: -5 }[event.key]
    const to = step ? now + step * (high - low) * 0.02 : { Home: low, End: high }[event.key]
    if (to === undefined) return
    event.preventDefault()
    event.stopPropagation()
    turn(to)
  }
  number.onfocus = () => number.select()
  number.oninput = () => { const typed = Number(number.value.replace(',', '.')); if (number.value.trim() && Number.isFinite(typed)) turn(typed) }
  number.onblur = () => { number.value = now.toFixed(2) }
  number.onkeydown = event => { if (event.key === 'Enter') { event.preventDefault(); number.blur() } }
  set(start)
  return { element, set }
}
