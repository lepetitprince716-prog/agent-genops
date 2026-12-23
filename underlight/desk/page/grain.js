/** The grain of the paper, drawn once as a picture. The filters in `paper.svg` would be worked out anew with every number that changes on a sheet. */
const SIDE = 640
async function draw() {
  const image = new Image(SIDE, SIDE), sharp = Math.max(1, devicePixelRatio)
  image.src = new URL('paper.svg', import.meta.url).href
  await image.decode()
  const canvas = new OffscreenCanvas(SIDE * sharp, SIDE * sharp)
  canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height)
  document.documentElement.style.setProperty('--grain', `url(${URL.createObjectURL(await canvas.convertToBlob())})`)
}
draw().catch(error => console.warn('Underlight', error))
