export function toPalette(s) {
  const mix = (a, b, p) => `color-mix(in oklab, ${a} ${p}%, ${b})`
  return {
    id: `pegbar-${s.id}`, name: s.name, light_theme: !s.dark,
    colors: {
      node_slot: {
        IMAGE: s.picture, MASK: s.picture, LATENT: s.picture, CONDITIONING: s.words, STRING: s.words,
        MODEL: s.model, CLIP: s.model, VAE: s.model, CONTROL_NET: s.model, STYLE_MODEL: s.model, CLIP_VISION: s.model, CLIP_VISION_OUTPUT: s.model, TAESD: s.model,
        NOISE: s.soft, GUIDER: s.soft, SAMPLER: s.soft, SIGMAS: s.soft, INT: s.soft, FLOAT: s.soft, BOOLEAN: s.soft, COMBO: s.soft,
        VIDEO: s.time, AUDIO: s.time, MESH: s.time, FILE_3D: s.time,
      },
      litegraph_base: {
        BACKGROUND_IMAGE: '', CLEAR_BACKGROUND_COLOR: 'transparent',
        NODE_TITLE_COLOR: s.ink, NODE_SELECTED_TITLE_COLOR: s.ink, NODE_TEXT_COLOR: s.soft, NODE_TEXT_HIGHLIGHT_COLOR: s.ink,
        NODE_DEFAULT_COLOR: s.sheet, NODE_DEFAULT_BGCOLOR: s.sheet, NODE_DEFAULT_BOXCOLOR: s.soft, NODE_DEFAULT_SHAPE: 2,
        NODE_BOX_OUTLINE_COLOR: s.ink, NODE_BYPASS_BGCOLOR: s.time, NODE_ERROR_COLOUR: s.wrong, DEFAULT_SHADOW_COLOR: s.shadow,
        WIDGET_BGCOLOR: s.well, WIDGET_OUTLINE_COLOR: s.well, WIDGET_TEXT_COLOR: s.ink, WIDGET_SECONDARY_TEXT_COLOR: s.soft, WIDGET_DISABLED_TEXT_COLOR: s.soft,
        LINK_COLOR: s.soft, EVENT_LINK_COLOR: s.you, CONNECTING_LINK_COLOR: s.you, BADGE_FG_COLOR: s.ink, BADGE_BG_COLOR: s.well,
      },
      comfy_base: {
        'fg-color': s.ink, 'bg-color': s.ground, 'comfy-menu-bg': s.sheet, 'comfy-menu-secondary-bg': s.well, 'comfy-input-bg': s.well,
        'input-text': s.ink, 'descrip-text': s.soft, 'drag-text': s.soft, 'error-text': s.wrong, 'border-color': s.well,
        'tr-even-bg-color': s.sheet, 'tr-odd-bg-color': s.well, 'content-bg': s.well, 'content-fg': s.ink, 'content-hover-bg': s.ground, 'content-hover-fg': s.ink,
        'bar-shadow': `${s.shadow} 0 0 0.5rem`, 'contrast-mix-color': s.ink,
        'interface-panel-surface': s.sheet, 'interface-stroke': 'transparent',
      },
      theme: {
        background: s.sheet, foreground: s.ink, card: s.sheet, popover: s.sheet, primary: s.you, secondary: s.well,
        muted: s.well, 'muted-foreground': s.soft, accent: mix(s.ground, s.sheet, 55), destructive: s.wrong, border: mix(s.ground, s.sheet, 60),
        input: s.well, ring: s.picture, node: s.sheet, 'node-foreground': s.ink, 'node-header': s.sheet, 'node-border': 'transparent', warning: s.wrong, 'shadow-color': s.shadow,
      },
    },
  }
}
const HOLES = `url("data:image/svg+xml,${encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 132 11"><rect x="0" y="2" width="34" height="7" rx="3.5"/><circle cx="66" cy="5.5" r="5"/><rect x="98" y="2" width="34" height="7" rx="3.5"/></svg>')}")`
export function toVars(s) {
  return Object.fromEntries(['glow', 'ground', 'rim', 'sheet', 'well', 'ink', 'soft', 'you', 'youInk', 'picture', 'words', 'time', 'wrong', 'shadow'].map(k => [`--peg-${k.toLowerCase()}`, s[k]]).concat([['--peg-radius', s.radius + 'px'], ['--peg-holes', HOLES], ['--peg-lit', s.lit ?? '#FFFFFF'], ['--peg-litink', s.litInk ?? '#1F2D33'], ['--peg-lamp', s.lamp ?? '#E9FFF8']]))
}
