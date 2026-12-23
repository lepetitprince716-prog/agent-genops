/** What the server last said, and the words and settings the person has not sent yet. */
export const desk = {
  opened: false, closed: false, language: '', depth: 'first', firstStart: false,
  cards: [], models: [], base: undefined, card: null, sheets: [], sheet: null, heard: {}, progress: {}, tasks: {}, waiting: null, questions: [], trouble: null, offers: new Set(),
  circle: '', slipOn: '', light: '', lampOn: '', lettering: '', lettersOn: '', savingOn: '', letterFor: null, words: '', next: '', open: '', hand: '', turning: false, connecting: false, menu: false, touched: {}, model: '', unsent: false, letterOut: false, takes: ''
}

const views = []
let due = false

export const view = draw => views.push(draw)


export function show() {
  if (due) return
  due = true
  queueMicrotask(() => { due = false; views.forEach(draw => draw(desk)) })
}

/** A card that needs nothing but words begins a sheet. Every other one goes on with a picture. */
export const onlyWords = card => Object.values(card.takes).every(what => what === 'words')

export const top = () => desk.sheet?.versions.find(version => version.id === desk.sheet.now) ?? null

/** What was drawn from words alone. A changed place keeps the words of the picture it was changed on. */
export function drawnFromWords(version) {
  while (version && !desk.cards.some(card => card.id === version.card && onlyWords(card))) version = desk.sheet.versions.find(other => other.id === version.source)
  return version ?? null
}

/** The model that would draw now: the person's own choice, the one of the version on top, or the one that suits this computer. */
export const model = () => desk.model || (drawnFromWords(top())?.card === desk.card.id ? drawnFromWords(top()).choice : desk.card.model)

export const nameOf = (sheet, version) => `${sheet}/${version}`

/** The file is part of the address because a version that is drawn again keeps its name. */
export const pictureAt = (name, file, width) => `/underlight/picture/${name}?${new URLSearchParams({ ...(width && { width }), file })}`

/** A version from before the dials has words for what are numbers now. */
function spelled(version, card) {
  const values = Object.entries(version?.settings ?? {}).filter(([name]) => version.touched.includes(name))
  return Object.assign({}, ...values.map(([name, value]) => card?.settings.find(setting => setting.id === name)?.stands_for?.[value] ?? { [name]: value }))
}

/** Take over the words and settings of the version on top, unless the person has begun to change them. */
export function followTop() {
  if (desk.unsent) return
  const version = drawnFromWords(top())
  if (!version && desk.waiting && !desk.waiting.given.sheet) {
    const { idea: words, settings: touched, model, card } = desk.waiting.given
    return void Object.assign(desk, { words, touched, model, card: desk.cards.find(known => known.id === card) ?? desk.card })
  }
  const card = desk.cards.find(card => card.id === version?.card) ?? desk.card
  desk.card = card
  desk.words = version?.idea ?? ''
  desk.touched = spelled(version, card)
  desk.model = version?.touched.includes('model') ? version.choice : ''
}

export function rest(sheet) {
  const drawn = sheet.versions.filter(version => version.picture)
  const shown = drawn.find(version => version.id === sheet.now) ?? drawn.at(-1)
  const known = { id: sheet.id, title: sheet.title, picture: shown?.id ?? '', file: shown?.picture ?? '' }
  const place = desk.sheets.findIndex(other => other.id === sheet.id)
  if (place < 0) desk.sheets.unshift(known)
  else desk.sheets[place] = known
}
