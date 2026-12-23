import { h } from '../dom.js'
import { TONES } from './rule.js'

const COLUMNS = 72, WIDE = 96, HIGH = 64, DOT = 10

/** The picture's own tones, from its darkest to its brightest: as high as there is much of it, in the colour it has there. */
export function tones() {
  const strip = h('canvas', { class: 'tones', 'aria-hidden': 'true' }), small = Object.assign(document.createElement('canvas'), { width: WIDE, height: HIGH }), brush = small.getContext('2d', { willReadFrequently: true })
  function show(picture) {
    brush.clearRect(0, 0, WIDE, HIGH)
    brush.drawImage(picture, 0, 0, WIDE, HIGH)
    const { data } = brush.getImageData(0, 0, WIDE, HIGH), many = new Float32Array(COLUMNS), sums = new Float32Array(COLUMNS * 3)
    for (let at = 0; at < data.length; at += 4) {
      if (data[at + 3] < 128) continue
      const light = .2126 * (data[at] / 255) ** 2.2 + .7152 * (data[at + 1] / 255) ** 2.2 + .0722 * (data[at + 2] / 255) ** 2.2, column = Math.min(COLUMNS - 1, Math.floor(Math.cbrt(light) * COLUMNS))
      many[column]++
      for (let part = 0; part < 3; part++) sums[column * 3 + part] += data[at + part]
    }
    const width = strip.width = Math.round(strip.clientWidth * devicePixelRatio), height = strip.height = Math.round(strip.clientHeight * devicePixelRatio), ink = strip.getContext('2d')
    const now = [...many].map((_, at) => ([-2, -1, 0, 1, 2].reduce((sum, by) => sum + (many[at + by] ?? 0) * (3 - Math.abs(by)), 0) / 9) ** .42)
    const highest = Math.max(...now)
    if (!highest || !width) return
    let last = [128, 128, 128]
    now.forEach((much, at) => {
      if (many[at]) last = [0, 1, 2].map(part => Math.round(sums[at * 3 + part] / many[at]))
      const tall = Math.max(devicePixelRatio, much / highest * height), left = Math.round(at / COLUMNS * width)
      ink.fillStyle = `rgb(${last})`
      if (many[at] || much) ink.fillRect(left, height - tall, Math.round((at + 1) / COLUMNS * width) - left, tall)
    })
  }
  return { element: strip, show }
}

/** One disc of colours for each third of the tones. Pulled toward a colour, these tones take it on; the middle is nothing. `set(said, start)`: away from `start` it is the person's, and yellow. */
export function discs(say, turned) {
  const made = TONES.map(tone => {
    const dot = h('i'), disc = h('div', { class: 'disc', tabindex: '0', role: 'slider', 'aria-label': say('grade.disc', { tone: say(`grade.${tone}`) }), 'aria-valuemin': '0', 'aria-valuemax': '100' }, dot)
    const name = h('button', { type: 'button', class: 'tone-name', title: say('grade.back'), onclick: () => move(...given) }, say(`grade.${tone}`))
    let x = 0, y = 0, given = [0, 0]

    function lie(from) {
      const strength = Math.hypot(x, y), hue = (Math.atan2(y, x) * 180 / Math.PI + 360) % 360
      dot.style.cssText = `--x: ${x}; --y: ${-y}`
      const mine = Math.hypot(x - given[0], y - given[1]) > .012
      disc.classList.toggle('pulled', mine)
      name.disabled = !mine
      disc.setAttribute('aria-valuenow', Math.round(strength * 100))
      disc.setAttribute('aria-valuetext', strength > .004 ? `${Math.round(hue)}°, ${Math.round(strength * 100)} %` : '0')
      if (from) turned({ [`${tone}_hue`]: Math.round(hue) % 360, [`${tone}_strength`]: Math.round(strength * 100) / 100 })
    }
    function move(across, up) {
      const far = Math.max(1, Math.hypot(across, up))
      ;[x, y] = [across / far, up / far]
      lie(true)
    }
    disc.onpointerdown = event => {
      if (event.button) return
      event.preventDefault()
      disc.focus({ preventScroll: true, focusVisible: false })
      disc.setPointerCapture(event.pointerId)
      const { left, top, width, height } = disc.getBoundingClientRect(), reach = width / 2 - DOT, to = one => move((one.clientX - left - width / 2) / reach, -(one.clientY - top - height / 2) / reach)
      const from = event.clientX, down = event.clientY, was = [x, y], onDot = event.target === dot
      if (!onDot) to(event)
      disc.onpointermove = one => onDot ? move(was[0] + (one.clientX - from) / reach, was[1] - (one.clientY - down) / reach) : to(one)
      disc.onpointerup = disc.onpointercancel = () => { disc.onpointermove = null }
    }
    disc.ondblclick = () => move(...given)
    disc.onkeydown = event => {
      const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[event.key]
      if (way) move(x + way[0] * .04, y + way[1] * .04)
      else if (['Home', 'Delete', 'Backspace'].includes(event.key)) move(...given)
      else return
      event.preventDefault()
    }
    return { element: h('div', { class: 'tone' }, disc, name), set(said, start) {
      const at = one => { const strength = one[`${tone}_strength`] ?? 0, turn = (one[`${tone}_hue`] ?? 0) * Math.PI / 180; return [strength * Math.cos(turn), strength * Math.sin(turn)] }
      given = at(start)
      ;[x, y] = at(said)
      lie(false)
    } }
  })
  return { elements: made.map(one => one.element), set: (said, start) => made.forEach(one => one.set(said, start)) }
}
