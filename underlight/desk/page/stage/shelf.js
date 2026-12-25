const PIECES = ['figure', 'two', 'box', 'ball', 'cylinder', 'table', 'wall', 'stairs']
const SHOWN = { ball: 0, wall: 30, stairs: 35 }

/** What can be put on the stage, as small grey shapes. A touch puts one into the middle; pulled, it goes along with the hand. */
export function shelf({ element, pieces, set, given, say, picture, put }) {
  const buttons = {}
  for (const piece of pieces ?? PIECES) {
    const button = buttons[piece] = document.createElement('button'), small = document.createElement('canvas')
    Object.assign(button, { type: 'button', title: say(`stage.shape.${piece}`) })
    button.setAttribute('aria-label', say('stage.put', { what: say(`stage.shape.${piece}`) }))
    Object.assign(small, { width: piece === 'two' ? 88 : 72, height: 72 })
    button.append(small)
    element.append(button)
    const person = more => ({ name: '', shape: 'figure', turn: 0, build: 'woman', height: 1.65, pose: 'at_ease', joints: {}, ...more })
    if (piece === 'two') two(small, person)
    else picture(piece === 'figure' ? person() : { name: '', shape: piece, turn: 0, size: given.shapes[piece], ...(piece === 'wall' && { window: [1.2, 1.2, 0.9] }) }, small, { from: SHOWN[piece] ?? 25 })
    let from = null
    button.onpointerdown = event => { delete button.dataset.pulled; if (!event.button) { from = [event.clientX, event.clientY]; button.setPointerCapture(event.pointerId) } }
    button.onpointermove = event => {
      if (!from || piece === 'two' || Math.hypot(event.clientX - from[0], event.clientY - from[1]) < 8) return
      const box = set.getBoundingClientRect()
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) return
      from = null
      button.dataset.pulled = 'yes'
      if (button.hasPointerCapture(event.pointerId)) button.releasePointerCapture(event.pointerId)
      put(piece, event)
    }
    button.onpointerup = button.onpointercancel = () => { from = null }
    button.onclick = () => { if (button.dataset.pulled) return delete button.dataset.pulled; put(piece) }
  }
  return buttons

  function two(small, person) {
    const half = document.createElement('canvas'), pen = small.getContext('2d')
    Object.assign(half, { width: small.width / 2, height: small.height })
    pen.clearRect(0, 0, small.width, small.height)
    given.pairs.talking.forEach(({ pose, turn }, n) => {
      picture(person({ pose, turn, ...(n && { build: 'man' }) }), half, { from: 0 })
      pen.drawImage(half, n * half.width, 0)
    })
  }
}
