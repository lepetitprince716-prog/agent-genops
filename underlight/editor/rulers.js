import { app } from '/scripts/app.js'
import { panel } from '/underlight/page/knobs/panel.js'
import { aside, fed, layOutField } from './aside.js'
import { holdBefore } from './developing.js'
import { foot, key } from './go.js'
import { openValues } from './head.js'
import { ask, hear, language, say } from './hub.js'
import { lampRows } from './lamps.js'
import { allTold, heed, layOut, outside, turn, values } from './live.js'
import { follow, moment } from './moment.js'
import { layAgain } from './place.js'
import { look, said, step, wordless } from './said.js'
import { current, facts, fields, giveBack, isBroken, lay, open, unwritten } from './sheet.js'
import { h } from './signs.js'
import { front, sheets, standing } from './table.js'
import { leaveToRulers } from './trouble.js'

const page = document.documentElement, SIDES = ['width', 'height'], NOT_COMPARED = ['prompt', 'idea', 'model'], ASKED_AGAIN = 1500, LONGEST = 120, HIDDEN = 100, RESTS = 150
for (const href of ['/underlight/page/knobs/knobs.css', new URL('./rulers.css', import.meta.url)]) document.head.append(Object.assign(document.createElement('link'), { rel: 'stylesheet', href }))

const acts = new Set()
/** The panel hears of everything: values, the run, and what this door finds out by asking. */
const tellNow = () => { clearTimeout(clock); cancelAnimationFrame(frame); clock = frame = 0; stand(); for (const act of acts) act(); leaveToRulers() }
let clock = 0, frame = 0
/** Once a frame is enough, however many moves of a hand come in between. A hidden page has no frames, so a clock runs beside. */
export const tell = () => { if (!clock) frame = requestAnimationFrame(tellNow), clock = setTimeout(tellNow, HIDDEN) }

/** What `knobs_of` said last, and for what. Something new is asked when no picture is on its way, so that its seconds are known. */
let told = null, asked = ''
const drawing = () => moment().phase === 'drawing'
const turnedTo = () => Object.fromEntries(Object.entries(values()).filter(([, its]) => its.turned).map(([name, its]) => [name, its.value]))
/** The desk refuses what is no setting of the card, such as the words, or a field nobody has filled in. */
function ofTheCard(settings) {
  const others = [...NOT_COMPARED, ...Object.keys(unwritten()), ...facts().taken ?? []]
  return Object.fromEntries(Object.entries(settings).filter(([name]) => !others.includes(name)))
}
async function askKnobs() {
  const mark = current()
  if (!mark?.card || !facts()) return
  const { version, card } = mark, sheet = version ? mark.sheet : '', model = values().model?.value ?? mark.choice
  const key = JSON.stringify([language(), sheet, version, card, model, mark.settings.styles?.map(({ name }) => name), facts().back, turnedTo()])
  if (key === asked || (drawing() && told?.card === card && told.model === model)) return
  asked = key
  try {
    const answer = await ask('knobs_of', { sheet, card, model, ...!version && { settings: ofTheCard(turnedTo()) } })
    if (key !== asked) return
    told = { ...answer, card, model }
  } catch (error) {
    if (key !== asked) return
    if (!error.trouble) return void setTimeout(() => { if (key === asked) asked = '', askKnobs() }, ASKED_AGAIN)
    told = null
  }
  tell()
}
const askAgain = () => { asked = ''; askKnobs() }
let resting = 0
/** While a hand turns, nothing is asked. */
const askSoon = () => { clearTimeout(resting); resting = setTimeout(askKnobs, RESTS) }

/** Only what has a field in this file can be turned here, or it would change nothing. */
const isHere = knob => knob.kind === 'size' ? SIDES.every(side => fields(side).length) : knob.of ? values()[knob.of] !== undefined : knob.style ? values().styles !== undefined : knob.id === 'model' || fields(knob.id).length > 0
let here = {}
function knobs() {
  const mark = current()
  if (!told || told.card !== mark?.card) return null
  if (here.told !== told || here.mark !== mark) here = { told, mark, its: { ...told, knobs: told.knobs.filter(isHere) } }
  return here.its
}

/** The sheets as the desk has them, for the picture that lay on top before. */
const papers = new Map(), last = new Map()
let lies = {}
const canCompare = version => version?.state === 'done' && version.picture && version.pieces?.length < 2 && version.card === current()?.card
function keep(paper) {
  papers.set(paper.id, paper)
  const top = paper.versions.find(({ id }) => id === paper.now)
  if (!canCompare(top) || (lies.sheet === paper.id && lies.version === top.id)) return
  if (lies.sheet === paper.id) last.set(paper.id, lies.version)
  lies = { sheet: paper.id, version: top.id }
}
async function askPaper() {
  const { sheet, version } = current() ?? {}
  if (!sheet || !version || papers.get(sheet)?.versions.some(({ id }) => id === version)) return
  keep(await ask('read_sheet', { sheet }).catch(() => ({ id: sheet, versions: [] })))
  tell()
}

export const topOf = () => { const paper = papers.get(current()?.sheet); return paper?.versions.find(({ id }) => id === paper.now) }
function versionBefore() {
  const paper = papers.get(current()?.sheet), version = topOf()
  if (!version) return null
  const known = paper.versions.find(({ id }) => id === (isBroken(version) ? lies.sheet === paper.id && lies.version : last.get(paper.id)))
  if (canCompare(known) && known !== version) return known
  return paper.versions.slice(0, paper.versions.indexOf(version)).reverse().find(canCompare) ?? null
}

/** The picture that this version goes on from, or the last one below it. */
export function under(version) {
  const { versions } = papers.get(current().sheet)
  return [version.before, version.source].map(name => versions.find(({ id, picture }) => id === name && id !== version.id && picture)).find(Boolean) ?? versions.slice(0, versions.indexOf(version)).reverse().find(canCompare)
}
export const knobAt = (id, style) => told?.knobs.find(knob => knob.id === id && (!style || knob.style === style))
export const atOnce = () => Boolean(told?.takes.at_once)

export const pictureAt = (version, file, more = {}) => `/underlight/picture/${current().sheet}/${version}?${new URLSearchParams({ ...more, file })}`
let kept = null
/** While the next one is drawn, what lay there before stays, so that nothing around the picture that comes up is empty. */
function before() {
  const { sheet } = current() ?? {}
  if (!drawing()) kept = { sheet, its: compared() }
  return kept?.sheet === sheet ? kept.its : null
}
/** Of a picture that did not come the values before are told too. The picture before lies there by itself then: `alone`. */
function compared() {
  const version = topOf(), alone = isBroken(version), other = (alone || canCompare(version)) && versionBefore()
  if (!other) return null
  const names = Object.keys({ ...other.settings, ...version.settings }).filter(name => !NOT_COMPARED.includes(name) && (values()[name] || told?.knobs.some(({ id }) => id === name)))
  const was = Object.fromEntries(names.filter(name => JSON.stringify(version.settings[name]) !== JSON.stringify(other.settings[name])).map(name => [name, other.settings[name]]))
  if (version.choice !== other.choice) was.model = other.choice
  if (version.prompt !== other.prompt && fields('prompt').length) was.idea = other.idea
  return { alone, version: other.id, picture: pictureAt(other.id, other.picture, { width: 640 }), was }
}

const isReady = () => !drawing() && (canCompare(topOf()) || isBroken(topOf())) && topOf().id === current().version
const isPlain = () => Boolean(current()?.version && facts()) && (said()?.prompt ?? facts().words) === facts().words && !values().model?.turned

export const door = {
  say, knobs, values, layOut, outside, before,
  heed(act) { acts.add(act); act(); return () => acts.delete(act) },
  turn({ model, ...given }, { still }) {
    if (model && !current().version) return void lay({ model })
    turn({ ...given, ...model && { model } }, { still })
  },
  letGo() { step(); askKnobs() },
  giveBack,
  putBefore() { const other = versionBefore(); return other && ask('put_on_top', { sheet: current().sheet, version: other.id }) },
  holdBefore: on => holdBefore(on && before()?.picture),
  // where a picture takes a moment only, the word stays while it is drawn, or it would blink with every turn
  canTryFive: () => isPlain() && (Boolean(told?.takes.quick) || isReady()),
  async tryFive(setting, style = '', given = []) {
    await allTold()
    for (let left = LONGEST; left && !isReady(); left--) await new Promise(done => setTimeout(done, 100))
    await ask('try_values', { setting, sheet: current().sheet, ...style && { style }, ...given.length && { values: given } })
  },
  isDrawing: drawing,
  wearsStyles: () => Boolean(said()),
  async openStyles() {
    const { openDrawers } = await import('/underlight/page/drawers/drawers.js'), { sheet, choice } = current()
    const turnTo = given => { door.turn(given, { still: false }); door.letGo() }
    openDrawers({
      on: 'style', language: language(), sheet, model: values().model?.value ?? choice, styles: values().styles?.value ?? [],
      wear: styles => turnTo({ styles }), drawWith: ({ model, base, styles = [] }) => turnTo({ base, styles, ...model && { model } }), lay: ({ sheet }) => open(sheet)
    })
  },
  async drawAtOnce(on) {
    if (told) told = { ...told, takes: { ...told.takes, at_once: on } }
    tell()
    await ask('draw_at_once', { on })
  },
  key: () => 'ulKnobs' in page.dataset ? key : null,
  others: () => beside().map(({ node, widget }) => ({ name: widget.label ?? widget.name, act() { layOutField(node, widget); laidOut++; look(true); tell() } })),
  extra: () => (knobs()?.writes ?? []).filter(({ id, above = {} }) => fields(id).length && Object.entries(above).every(([name, least]) => values()[name]?.value > least)).map(written)
}

const writings = new Map()
/** What one writes besides the prompt, in one line that grows with it. */
function written({ id, name }) {
  if (!writings.has(id)) {
    const field = h('textarea', { rows: 1, spellcheck: false, onchange: () => { turn({ [id]: field.value }); step() } })
    writings.set(id, h('label', { className: 'ul-writes' }, h('span'), field))
  }
  const row = writings.get(id), [label, field] = row.children, its = values()[id]
  label.textContent = name
  row.classList.toggle('ul-mine', Boolean(its?.held && its.value))
  if (document.activeElement !== field && field.value !== its?.value) field.value = its?.value ?? ''
  return row
}

const beside = () => aside((knobs()?.writes ?? []).map(({ id }) => id))
let rows = null, stoodFor = [], laidOut = 0
const cover = document.head.appendChild(document.createElement('style'))

/** The panel stands where the values are open and somebody has said what can be turned. ComfyUI's own rows for the same values are away as soon as the panel could stand. */
function stand() {
  const known = Boolean(page.dataset.underlight && app.canvas?.graph === front() && knobs()?.knobs.length)
  const now = page.dataset.underlight && (said() ? 'ulValues' in page.dataset && said() : wordless()), stands = Boolean(now && known)
  const stoodNow = [current(), told, now?.node, stands, laidOut, known]
  if (stands === 'ulKnobs' in page.dataset && stoodNow.every((one, place) => one === stoodFor[place])) return
  stoodFor = stoodNow
  const names = known ? [...knobs().knobs.flatMap(({ id, kind, of }) => of ? lampRows() : kind === 'size' ? [...SIDES, 'shape'] : [id]), 'model', ...knobs().writes.map(({ id }) => id)] : []
  const places = names.flatMap(name => { const its = fields(name)[0]; return its ? sheets().filter(({ node }) => node.widgets?.includes(its)).map(({ node }) => [node.id, its.name]) : [] })
  const all = known ? sheets() : [], choices = all.flatMap(({ node }) => ['kind', 'shape', 'give_back'].map(name => [node.id, `underlight_${name}`]))
  const waiting = known ? beside().filter(({ isOut }) => !isOut).map(({ node, widget }) => [node.id, widget.name]) : []
  const at = node => `:root[data-underlight-sheet] .lg-node[data-node-id="${node}"]`
  const text = [
    ...[...places, ...choices, ...waiting, ...all.flatMap(fed)].map(([node, name]) => `${at(node)} [data-widget-name="${CSS.escape(String(name))}"] { display: none; }`),
    ...all.map(({ node }) => `${at(node.id)} [data-testid=advanced-inputs-button] { display: none; }`)
  ].join('\n')
  const changed = cover.textContent !== text
  if (changed) cover.textContent = text
  if (stands === 'ulKnobs' in page.dataset) return void (changed && layAgain())
  if (stands) {
    rows ??= panel(door)
    if (rows.parentElement !== foot) foot.append(rows)
  }
  page.toggleAttribute('data-ul-knobs', stands)
  layAgain()
}

heed(() => { askSoon(); tell() })
follow(() => { askSoon(); askPaper(); tell() })
new MutationObserver(tell).observe(page, { attributes: true, attributeFilter: ['data-ul-values', 'data-underlight-sheet'] })
hear(news => {
  if (news.kind === 'sheet' && news.sheet.id === current()?.sheet) keep(news.sheet), tell()
  if (news.kind === 'settings') askAgain()
  if (news.kind !== 'turned' || news.sheet !== current()?.sheet) return
  // What an AI lays out or turns is seen at once.
  if (Object.values(news.turned).some(({ by }) => by !== 'person') || String(news.outside) !== String(facts()?.outside)) openValues()
})
/** The sheet is seen only when its rulers stand, or it would grow under the eye. */
standing(async (all, why) => {
  here = {}
  if (why !== 'left') await Promise.all([askKnobs(), askPaper()])
  tellNow()
})
