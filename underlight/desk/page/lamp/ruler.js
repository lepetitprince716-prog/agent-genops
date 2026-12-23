/**
 * One value on a short pencil line: drag, wheel, arrow keys, or type the number. The quiet dot is where it was given; away from
 * there it is the person's and yellow, and a touch on the name, or a double click, gives it back.
 * `ends` are the words at both sides, or none. `turned(value)` follows the hand; `set(value, given)` puts it there from outside.
 */
export function ruler({ name, back, ends, low, high, turned }) {
  const element = document.createElement('div')
  element.className = 'ruler'
  element.innerHTML = '<button type="button" class="name"></button><span class="line"><span class="track" role="slider" tabindex="0"><i class="dot"></i><i class="way"></i><i class="knob"></i></span><span class="end"></span><span class="end"></span></span><input inputmode="decimal" autocomplete="off">'
  const [title, line, number] = element.children, [track, left, right] = line.children
  title.textContent = name
  ;[left, right].forEach((end, n) => { end.textContent = ends?.[n] ?? ''; end.hidden = !ends })
  track.setAttribute('aria-label', name)
  track.setAttribute('aria-valuemin', low)
  track.setAttribute('aria-valuemax', high)
  number.setAttribute('aria-label', name)
  const share = value => (value - low) / (high - low)
  track.style.setProperty('--from', share(low < 0 ? 0 : low))
  let now, start = low

  function set(value, given = start) {
    start = given
    track.style.setProperty('--dot', share(start))
    now = Math.round(Math.min(high, Math.max(low, value)) * 100) / 100 || 0
    track.style.setProperty('--at', share(now))
    track.style.setProperty('--begin', Math.min(share(now), share(low < 0 ? 0 : low)))
    track.style.setProperty('--long', Math.abs(share(now) - share(low < 0 ? 0 : low)))
    track.setAttribute('aria-valuenow', now)
    if (ends) track.setAttribute('aria-valuetext', `${now} (${ends[now < (low + high) / 2 ? 0 : 1]})`)
    const mine = Math.abs(now - start) > 0.004
    element.classList.toggle('yours', mine)
    title.disabled = !mine
    title.title = mine ? back : ''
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
  title.onclick = () => turn(start)
  track.ondblclick = () => turn(start)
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
  return { element, set }
}
