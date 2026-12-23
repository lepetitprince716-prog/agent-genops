import { standing } from './table.js'

const PANE = 960

standing(sheets => document.documentElement.toggleAttribute('data-ul-pane', sheets.length > 0 && innerWidth <= PANE))
