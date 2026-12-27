import { h } from './dom.js'
import { ask } from './server.js'
import { desk, nameOf, show } from './state.js'
import { linesCard } from './taking.js'
import { ruler, styled } from './finish/beside.js'

const RULERS = { detail: ['few', 'all'], weight: ['thin', 'thick'] }, STEPS = { klein: { detail: 0.5 } }
/** What somebody turned on the rulers of the lines. It stays for the next picture. */
let turned = {}, lifted = ''
export const isTraced = version => version?.state === 'done' && version.card === linesCard()?.id
export const turnedFor = card => card === linesCard() ? { ...turned } : {}

/** How much is drawn, and how thick. Over lines that are there already they stand where those were drawn. The model hears no more than three steps of detail. */
export function linesRulers(card, version, way) {
  if (card !== linesCard() || !version?.picture) return null
  const settings = card.settings.filter(({ id }) => id in RULERS), name = nameOf(desk.sheet.id, version.id)
  if (isTraced(version) && lifted !== name) turned = Object.fromEntries(settings.map(({ id, default: usual }) => [id, version.settings[id] ?? usual, usual]).filter(([, now, usual]) => now !== usual))
  lifted = name
  styled()
  return h('div', { class: 'two-rulers' }, ...settings.map(setting => ruler({ ...setting, step: STEPS[way]?.[setting.id] ?? setting.step, tested: setting.default, ends: RULERS[setting.id].map(end => `card.${card.id}.${end}`) }, turned[setting.id] ?? null, value => { if (value === null) delete turned[setting.id]; else turned[setting.id] = value }, () => {})))
}

const looksLike = {}
let offered = {}

/** Which of a card's ways lies ready for this picture. One that somebody pressed stays; before that a picture may say itself whether it is drawn or a photo. */
export function wayFor(card, kinds, version) {
  const name = nameOf(desk.sheet.id, version.id)
  if (offered.name !== name && desk.kind === offered.way) desk.kind = ''
  if (kinds.some(({ id }) => id === desk.kind)) return desk.kind
  if (card === linesCard() && !isTraced(version) && !(name in looksLike)) learn(name, version)
  pressed = ''
  offered = { name, way: kinds.length > 1 ? isTraced(version) ? version.choice : looksLike[name] || kinds[0].id : '' }
  return offered.way
}

let pressed = ''
/** The way somebody pressed, not the one that lay ready. */
export const chosenWay = () => pressed === desk.kind ? pressed : ''

export function chooseWay(way) {
  offered = {}
  pressed = way
  desk.kind = way
  show()
}

async function learn(name, version) {
  looksLike[name] = ''
  const answer = await ask('way_to_lines', { sheet: desk.sheet.id, version: version.id })
  looksLike[name] = answer.ok ? answer.result.model : ''
  if (offered.name === name && desk.kind === offered.way) desk.kind = ''
  show()
}
