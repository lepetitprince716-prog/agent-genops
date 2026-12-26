const PATHS = {
  back: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
  close: '<path d="m6 6 12 12"/><path d="M18 6 6 18"/>',
  check: '<path d="m4.5 12.5 5 5L19.5 7"/>',
  undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  save: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/>',
  circle: '<path d="M8.6 4.4C4.8 5.6 2.6 8.8 3 12.4c.5 4.6 4.9 7.7 9.8 7.2 4.9-.5 8.6-4.3 8.2-8.7C20.6 6.5 16 3.8 11.3 4.3c-2 .2-3.7.9-4.9 1.9"/>',
  move: '<path d="M4 7.5c2.7-3 5.3-3 8 0s5.3 3 8 0"/><path d="M4 16.5c2.7-3 5.3-3 8 0s5.3 3 8 0"/>',
  file: '<path d="M4 19V6a1.5 1.5 0 0 1 1.5-1.5h4l2.5 3h6.5A1.5 1.5 0 0 1 20 9v10a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z"/>',
  more: '<path d="m7 10 5 5 5-5"/>',
  tune: '<path d="M4 7h9"/><path d="M19 7h1"/><circle cx="16" cy="7" r="2.6"/><path d="M4 17h1"/><path d="M11 17h9"/><circle cx="8" cy="17" r="2.6"/>',
  inside: '<path d="m12.8 2.2a2 2 0 0 0-1.6 0L2.6 6.1a1 1 0 0 0 0 1.8l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 0-1.8z"/><path d="M2 12a1 1 0 0 0 .6.9l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 .6-.9"/><path d="M2 17a1 1 0 0 0 .6.9l8.6 3.9a2 2 0 0 0 1.6 0l8.6-3.9a1 1 0 0 0 .6-.9"/>',
  pull: '<path d="m8.5 7-5 5 5 5"/><path d="m15.5 7 5 5-5 5"/>',
  step: '<path d="m14.5 6-6 6 6 6"/>',
  less: '<path d="M6 12h12"/>',
  plus: '<path d="M6 12h12"/><path d="M12 6v12"/>',
  pause: '<path fill="currentColor" d="M7 5h2.6v14H7zM14.4 5H17v14h-2.6z"/>',
  play: '<path fill="currentColor" d="M6 4.5v15a1 1 0 0 0 1.5.86l12.4-7.5a1 1 0 0 0 0-1.72L7.5 3.64A1 1 0 0 0 6 4.5z"/>',
  image: '<rect x="3.5" y="4.5" width="17" height="15" rx="1.5"/><path d="m4 17 5-5.5 4 4 2.5-2.5 5 5"/><circle cx="15.5" cy="9" r="1.5"/>',
  copy: '<rect x="8.5" y="8.5" width="11.500" height="11.500" rx="1.500"/><path d="M15.500 8.500V5.500A1.500 1.500 0 0 0 14 4H5.500A1.500 1.500 0 0 0 4 5.500V14a1.500 1.500 0 0 0 1.500 1.500h3"/>',
  brush: '<path d="M20.500 3.500c-4.500 1.700-8.800 5-11 8.700l2.300 2.300c3.700-2.200 7-6.500 8.700-11z"/><path d="M8.300 13.800c-2.200 0-3.200 1.400-3.400 3.300-.1 1.300-.7 2.200-1.700 2.700 3.500.9 7.200-.2 7.400-3.700"/>',
  search: '<circle cx="11" cy="11" r="6"/><path d="m15.5 15.5 4.500 4.500"/>',
  heart: '<path d="M12 20 4.800 12.900a4.500 4.500 0 0 1 6.400-6.300l.8.8.8-.8a4.500 4.500 0 0 1 6.400 6.300z"/>',
  again: '<path d="M20 12a8 8 0 1 1-2.400-5.700"/><path d="M20.500 3v5h-5"/>',
  why: '<circle cx="12" cy="12" r="9.6"/><path d="M8.9 9.2a3.15 3.15 0 0 1 6.2.7c0 2.100-3.100 2.500-3.100 4.300"/><path d="M12 17.200v.1"/>',
  larger: '<path d="M14 4h6v6M20 4l-6.500 6.500M10 20H4v-6M4 20l6.500-6.500"/>',
  beyond: '<path d="M6 2.500V18h15.500M2.500 6H18v15.500"/>',
  shelves: '<rect x="4" y="3.5" width="16" height="17" rx="1.5"/><path d="M4 12h16M10.4 7.8h3.2M10.4 16.2h3.2"/>',
  look: '<circle cx="12" cy="12" r="4.6"/><path fill="currentColor" d="M12 7.4a4.6 4.6 0 0 1 0 9.2z"/><path d="M12 2.6v1.8M12 19.6v1.8M2.6 12h1.8M19.6 12h1.8M5.4 5.4l1.2 1.2M17.4 17.4l1.2 1.2M18.6 5.4l-1.2 1.2M6.6 17.4l-1.2 1.2"/>',
  globe: '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17"/><path d="M12 3.5c5 5 5 12 0 17c-5-5-5-12 0-17z"/>',
  pin: '<path d="M9 3.500h6l-.800 6.200 3 3.300v1.500H6.800V13l3-3.300z"/><path d="M12 14.500V21"/>',
  pictures: '<rect x="3.5" y="7.5" width="13" height="13" rx="1.3"/><path d="M8 4h11.2A1.3 1.3 0 0 1 20.5 5.3V16"/>',
  quarters: '<rect x="4" y="4" width="7" height="7" rx="1"/><rect x="13" y="4" width="7" height="7" rx="1"/><rect x="4" y="13" width="7" height="7" rx="1"/><rect x="13" y="13" width="7" height="7" rx="1"/>',
  pen: '<path d="M4 20.5 5.2 15 16.5 3.7a1.8 1.8 0 0 1 2.6 0l1.2 1.2a1.8 1.8 0 0 1 0 2.6L9 18.8z"/>',
  bones: '<circle cx="12" cy="4.6" r="2.2"/><path d="M12 6.8v7.4M12 9.4 6.4 12.6M12 9.4l5.6 3.2M12 14.2 8.4 20.4M12 14.2l3.6 6.2"/>',
  solid: '<path d="M12 3 4 7.4v9.2L12 21l8-4.4V7.4z"/><path d="M4 7.4l8 4.4 8-4.4M12 11.8V21"/>',
  light: '<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.6 5.6 7 7M17 17l1.4 1.4M18.4 5.6 17 7M7 17l-1.4 1.4"/>',
  plug: '<path d="M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>'
}

const parsed = inside => Object.assign(document.createElement('template'), { innerHTML: inside }).content.firstChild

export const icon = name => parsed(`<svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${PATHS[name]}</svg>`)

export const arrow = () => parsed('<svg class="wax" viewBox="0 0 20 20" aria-hidden="true"><path d="M1 10.5C6 9.8 12 10.3 18 10M11.5 3.5 18.5 10 12 16.8"/></svg>')
