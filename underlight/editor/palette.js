const drawn = (width, height, inside) => `url("data:image/svg+xml,${encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}">${inside}</svg>`)}")`
const both = (name, draw) => ({ [`ul-slot${name}`]: draw(34, 9), [`ul-hole${name}`]: draw(10, 10) })
const peg = (width, height, more) => `<rect x="10" y="10" width="${width}" height="${height}" rx="${height / 2}" ${more}/>`
/** The holes in a sheet, the light that comes up around them, and the edge of the paper seen inside of them. */
const HOLES = {
  ...both('', (width, height) => drawn(width, height, `<rect width="${width}" height="${height}" rx="${height / 2}"/>`)),
  ...both('-glow', (width, height) => drawn(width + 20, height + 20, `<filter id="f" x="-1" y="-2" width="3" height="5"><feGaussianBlur stdDeviation="2.6"/></filter>${peg(width, height, 'fill="#78C8BA" stroke="#78C8BA" stroke-width="2.5" filter="url(#f)"')}`)),
  ...both('-edge', (width, height) => drawn(width, height, `<linearGradient id="g" x2="0" y2="1"><stop stop-color="#000E12" stop-opacity=".62"/><stop offset=".6" stop-color="#000E12" stop-opacity=".12"/></linearGradient><rect width="${width}" height="${height}" fill="url(#g)"/>`)),
}

const KINDS = {
  picture: ['IMAGE', 'MASK', 'LATENT'],
  words: ['CONDITIONING', 'STRING'],
  model: ['MODEL', 'CLIP', 'VAE', 'CONTROL_NET', 'STYLE_MODEL', 'CLIP_VISION', 'CLIP_VISION_OUTPUT', 'TAESD'],
  soft: ['NOISE', 'GUIDER', 'SAMPLER', 'SIGMAS', 'INT', 'FLOAT', 'BOOLEAN', 'COMBO'],
  time: ['VIDEO', 'AUDIO', 'MESH', 'FILE_3D'],
}

export const wireColors = skin => Object.fromEntries(Object.entries(KINDS).flatMap(([kind, types]) => types.map(type => [type, skin[kind]])))

/** The names ComfyUI's own theme uses, so that its panels and menus wear the skin too. */
export function themeVars(skin) {
  const between = share => `color-mix(in oklab, ${skin.ground} ${share}%, ${skin.bar})`
  return {
    background: skin.bar, foreground: skin.ink, card: skin.bar, popover: skin.bar, primary: skin.picture, secondary: skin.barWell,
    muted: skin.barWell, 'muted-foreground': skin.soft, accent: between(55), destructive: skin.wrong, border: between(60),
    input: skin.barWell, ring: skin.picture, node: skin.sheet, 'node-foreground': skin.ink, 'node-header': skin.sheet, 'node-border': 'transparent',
    'node-radius': '3px', 'node-title-font-size': '24px', warning: skin.wrong, 'shadow-color': skin.shadow,
    'fg-color': skin.ink, 'bg-color': skin.ground, 'comfy-menu-bg': skin.bar, 'comfy-menu-secondary-bg': skin.barWell, 'comfy-input-bg': skin.barWell,
    'input-text': skin.ink, 'descrip-text': skin.soft, 'drag-text': skin.soft, 'error-text': skin.wrong, 'border-color': skin.barWell,
    'tr-even-bg-color': skin.bar, 'tr-odd-bg-color': skin.barWell, 'content-bg': skin.barWell, 'content-fg': skin.ink,
    'content-hover-bg': skin.ground, 'content-hover-fg': skin.ink, 'interface-panel-surface': skin.bar, 'interface-stroke': 'transparent',
    ...Object.fromEntries(Object.entries(wireColors(skin)).map(([type, color]) => [`color-datatype-${type}`, color])),
  }
}

/** Every colour of the skin as `--ul-<name in small letters>`. */
export const skinVars = skin => ({ ...Object.fromEntries(Object.entries(skin).filter(([name]) => name !== 'id' && name !== 'dark').map(([name, value]) => [`ul-${name.toLowerCase()}`, value])), 'ul-tint': skin.dark ? '.65' : '.35', ...HOLES })

/** Colours the canvas itself draws with: wires, and whole nodes where the old renderer is on. */
export const canvasColors = skin => ({
  NODE_TITLE_COLOR: skin.ink, NODE_SELECTED_TITLE_COLOR: skin.ink, NODE_TEXT_COLOR: skin.soft, NODE_TEXT_HIGHLIGHT_COLOR: skin.ink,
  NODE_DEFAULT_COLOR: skin.sheet, NODE_DEFAULT_BGCOLOR: skin.sheet, NODE_DEFAULT_BOXCOLOR: skin.soft, NODE_DEFAULT_SHAPE: 2,
  NODE_BOX_OUTLINE_COLOR: skin.ink, NODE_BYPASS_BGCOLOR: skin.time, NODE_ERROR_COLOUR: skin.wrong, DEFAULT_SHADOW_COLOR: skin.shadow,
  WIDGET_BGCOLOR: skin.well, WIDGET_OUTLINE_COLOR: skin.well, WIDGET_TEXT_COLOR: skin.ink, WIDGET_SECONDARY_TEXT_COLOR: skin.soft,
  WIDGET_DISABLED_TEXT_COLOR: skin.soft, LINK_COLOR: skin.soft, EVENT_LINK_COLOR: skin.you, CONNECTING_LINK_COLOR: skin.you,
  BADGE_FG_COLOR: skin.ink, BADGE_BG_COLOR: skin.well,
})
