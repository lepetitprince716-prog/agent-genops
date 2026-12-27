/** The roles of roles.css for a script that needs them as numbers or for a canvas. The page has to have the style sheet. */
const said = (name, element = document.documentElement) => getComputedStyle(element).getPropertyValue(name).trim()

/** For `font` of a canvas or a style: `fontOf('small')`. `element` when it speaks another language than the page. */
export const fontOf = (role, element) => said(`--type-${role}`, element)

/** The typefaces of a voice for a canvas that has sizes of its own: `faceOf('file')`. */
export const faceOf = voice => said(`--${voice}`)

/** `[size, line height]` in pixels: `sizeOf('sentence')`, or one of its steps, `sizeOf('sentence-low')`. */
export const sizeOf = role => said(`--at-${role}`).split('/').map(parseFloat)
