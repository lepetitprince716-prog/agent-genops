const HOLES = encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 132 11"><rect y="2" width="34" height="7" rx="3.5"/><circle cx="66" cy="5.5" r="5"/><rect x="98" y="2" width="34" height="7" rx="3.5"/></svg>')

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
  const between = share => `color-mix(in oklab, ${skin.ground} ${share}%, ${skin.sheet})`
  return {
    background: skin.sheet, foreground: skin.ink, card: skin.sheet, popover: skin.sheet, primary: skin.picture, secondary: skin.well,
    muted: skin.well, 'muted-foreground': skin.soft, accent: between(55), destructive: skin.wrong, border: between(60),
    input: skin.well, ring: skin.picture, node: skin.sheet, 'node-foreground': skin.ink, 'node-header': skin.sheet, 'node-border': 'transparent',
    'node-radius': '6px', 'node-title-font-size': '19px', warning: skin.wrong, 'shadow-color': skin.shadow,
    'fg-color': skin.ink, 'bg-color': skin.ground, 'comfy-menu-bg': skin.sheet, 'comfy-menu-secondary-bg': skin.well, 'comfy-input-bg': skin.well,
    'input-text': skin.ink, 'descrip-text': skin.soft, 'drag-text': skin.soft, 'error-text': skin.wrong, 'border-color': skin.well,
    'tr-even-bg-color': skin.sheet, 'tr-odd-bg-color': skin.well, 'content-bg': skin.well, 'content-fg': skin.ink,
    'content-hover-bg': skin.ground, 'content-hover-fg': skin.ink, 'interface-panel-surface': skin.sheet, 'interface-stroke': 'transparent',
    ...Object.fromEntries(Object.entries(wireColors(skin)).map(([type, color]) => [`color-datatype-${type}`, color])),
  }
}

export function skinVars(skin) {
  const own = ['glow', 'ground', 'rim', 'sheet', 'well', 'ink', 'soft', 'you', 'youInk', 'picture', 'wrong', 'shadow', 'lit', 'litInk', 'lamp']
  return { ...Object.fromEntries(own.map(name => [`ul-${name.toLowerCase()}`, skin[name]])), 'ul-holes': `url("data:image/svg+xml,${HOLES}")` }
}

/** Colours the canvas itself draws with: wires, and whole nodes where the old renderer is on. */
export const canvasColors = skin => ({
  NODE_TITLE_COLOR: skin.ink, NODE_SELECTED_TITLE_COLOR: skin.ink, NODE_TEXT_COLOR: skin.soft, NODE_TEXT_HIGHLIGHT_COLOR: skin.ink,
  NODE_DEFAULT_COLOR: skin.sheet, NODE_DEFAULT_BGCOLOR: skin.sheet, NODE_DEFAULT_BOXCOLOR: skin.soft, NODE_DEFAULT_SHAPE: 2,
  NODE_BOX_OUTLINE_COLOR: skin.ink, NODE_BYPASS_BGCOLOR: skin.time, NODE_ERROR_COLOUR: skin.wrong, DEFAULT_SHADOW_COLOR: skin.shadow,
  WIDGET_BGCOLOR: skin.well, WIDGET_OUTLINE_COLOR: skin.well, WIDGET_TEXT_COLOR: skin.ink, WIDGET_SECONDARY_TEXT_COLOR: skin.soft,
  WIDGET_DISABLED_TEXT_COLOR: skin.soft, LINK_COLOR: skin.soft, EVENT_LINK_COLOR: skin.you, CONNECTING_LINK_COLOR: skin.you,
  BADGE_FG_COLOR: skin.ink, BADGE_BG_COLOR: skin.well,
})
