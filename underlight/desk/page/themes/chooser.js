import { h } from '../dom.js'
import { canBeRead, say } from '../server.js'
import { desk, nameOf, pictureAt, show, top } from '../state.js'
import { icon } from '../icons.js'
import { act } from '../sign.js'
import { slim } from '../knobs/slim.js'
import { choose, chosen, colours, heedLook, layFile, pull } from './look.js'

document.head.append(h('link', { rel: 'stylesheet', href: new URL('./themes.css', import.meta.url).href }))

const PICKED = ['room', 'paper', 'light', 'touch'], WHENS = { night: 'desk.light.night', day: 'desk.light.lit', system: 'themes.system' }
const TAKEN = '.png,.jpg,.jpeg,.webp,.tif,.tiff,.bmp,.gif,.avif', LARGEST = 200e6
let settledColours = '', among = false, said = '', busy = false, shown = ''

heedLook(() => { dress(); show() })

/** What the menu shows of the look, for `fill`. Colours that are being pulled at are not in it, or the hand would lose its hold. */
export const lookKey = () => { const { skin, theme, when, wallpaper, own } = chosen() ?? {}; return [skin, theme, when, wallpaper, own?.name, among, said, busy, desk.sheet?.now, settledColours] }

async function send(change, sent) {
  said = await choose(change, sent)
  settledColours = PICKED.map(name => chosen().own[name]).join()
  show()
}

/** Every theme as a small piece of this very desk: its picture under the lamp, and what the person said. */
const styles = document.head.appendChild(h('style', {}))
async function dress() {
  const { when, own } = chosen(), wanted = JSON.stringify([when, own])
  if (desk.menu !== 'look' || shown === wanted) return
  shown = wanted
  const css = await colours(chosen(), '&pieces')
  if (css && shown === wanted) styles.textContent = css
}

const picture = () => { const version = top(); return version?.picture ? pictureAt(nameOf(desk.sheet.id, version.id), version.picture, 320) : '/underlight/page/draw.webp' }
const words = () => (top()?.idea || desk.sheet?.title || say('desk.title.words')).trim()

function piece(theme) {
  const { own, theme: now } = chosen(), name = theme === 'own' ? own.name || say('themes.own') : say(`themes.${theme}`)
  const pick = () => { if (chosen().theme !== theme) send({ theme }) }
  return h('label', { class: 'theme', 'data-theme': theme },
    h('input', { type: 'radio', name: 'theme', value: theme, checked: now === theme, 'aria-label': name, onchange: pick }),
    h('span', { class: 'piece', 'aria-hidden': 'true' },
      h('span', { class: 'said-it' }, h('span', { class: 'slip-of' }, words()), h('i', { class: 'written' }), h('i', { class: 'turned' })),
      h('span', { class: 'under-lamp' }, h('img', { src: picture(), alt: '' })),
      h('i', { class: 'flap' }), h('i', { class: 'flap' }), h('i', { class: 'flap' })),
    h('span', { class: `called ${theme === 'own' && own.name ? 'theirs' : ''}`, 'data-pen': 'ring' }, name))
}

/** What the desk is made of, each with the newest pictures of this very desk. */
function skins() {
  const { skin: now, skins } = chosen(), mine = desk.sheets.filter(({ picture }) => picture).slice(0, 3).map(one => pictureAt(nameOf(one.id, one.picture), one.file, 320))
  return h('div', { class: 'themes skins', role: 'radiogroup', 'aria-label': say('themes.skins') }, ...skins.map(skin => h('label', { class: 'theme' },
    h('input', { type: 'radio', name: 'skin', value: skin, checked: now === skin, 'aria-label': say(`themes.skin.${skin}`), onchange: () => { if (chosen().skin !== skin) send({ skin }) } }),
    h('span', { class: 'made-of', 'data-skin': skin, 'aria-hidden': 'true' }, h('i', { class: 'note-of' }), ...Array.from({ length: 3 }, (_, place) => h('span', {}, h('img', { src: mine[place] ?? '/underlight/page/draw.webp', alt: '' })))),
    h('span', { class: 'called', 'data-pen': 'ring' }, say(`themes.skin.${skin}`)))))
}

function wells() {
  const { own } = chosen()
  const well = name => h('label', { class: 'well' },
    h('input', { type: 'color', value: own[name].toLowerCase(), 'aria-label': say(`themes.${name}`),
      oninput: event => pull({ own: { ...chosen().own, [name]: event.target.value.toUpperCase() } }),
      onchange: event => send({ own: { ...chosen().own, [name]: event.target.value.toUpperCase() } }, { colours: { [name]: event.target.value } }) }),
    h('span', {}, say(`themes.${name}`)))
  const name = h('input', { class: `their-name ${own.name ? 'given' : ''}`, id: 'theme-name', value: own.name, placeholder: say('themes.name'), 'aria-label': say('themes.name'), maxLength: 40, autocomplete: 'off', spellcheck: false,
    onkeydown: event => { if (event.key === 'Enter') name.blur() },
    onchange: () => send({ own: { ...chosen().own, name: name.value.trim() } }, { theme_name: name.value.trim() || ' ' }) })
  return h('div', { class: 'own-theme' }, h('div', { class: 'wells' }, ...PICKED.map(well)),
    h('div', { class: 'named-so' }, name, act('undo', say('themes.back'), { onclick: () => send({}, { colours: Object.fromEntries(PICKED.map(one => [one, ''])) }) })))
}

const file = h('input', { type: 'file', accept: TAKEN, hidden: true, onchange: () => { layDown(file.files[0]); file.value = '' } })
document.body.append(file)

/** A file for behind the desk, chosen or dropped on its place in the menu. */
export async function layDown(one) {
  if (!one || busy) return
  if (one.size > LARGEST) said = say('trouble.wallpaper_too_large', { given: one.name })
  else if (!await canBeRead(one)) said = say('desk.file_not_read', { file: one.name })
  else {
    busy = true
    show()
    said = await layFile(one).catch(() => say('desk.closed'))
    busy = false
  }
  if (!said) among = false
  show()
}
export const isWallpaper = target => Boolean(target?.closest?.('#behind'))

/** `slim` turns numbers, and the one for the wallpaper is kept when the hand is off. */
function much(name) {
  const rest = chosen().rests[name]
  const one = slim({ name: say(`themes.${name}`), back: say('themes.back'), low: 0, high: 100, digits: 0, letGo: () => { one.set(rest, rest); send({ [name]: rest }) },
    turned: value => pull({ [name]: value }), rested: value => send({ [name]: value }) })
  one.set(chosen()[name], rest,chosen().by_hand.includes(name))
  return one.element
}

function behind() {
  const { wallpaper } = chosen(), mine = desk.sheets.filter(({ picture }) => picture)
  const from = (id, version, given, title) => h('button', { type: 'button', class: 'from-mine', 'aria-label': title, disabled: busy, onclick: async () => { busy = true; show(); await send({}, { wallpaper: `${id}/${version}` }); busy = false; among = Boolean(said); show() } }, h('img', { src: pictureAt(nameOf(id, version), given, 160), alt: '', loading: 'lazy' }))
  return h('div', { id: 'behind' },
    h('div', { class: 'behind-row' },
      act('image', say('themes.wallpaper'), { 'aria-expanded': String(among), onclick: () => { among = !among; said = ''; show() } }),
      wallpaper && act('close', say('themes.away'), { onclick: () => { among = false; send({ wallpaper: '' }, { wallpaper: 'none' }) } })),
    among && h('div', { class: 'to-lay' },
      h('button', { type: 'button', class: 'from-file', disabled: busy, onclick: () => file.click() }, icon('file'), h('span', {}, say('themes.file'))),
      ...mine.map(one => from(one.id, one.picture, one.file, one.title))),
    said && h('p', { class: 'line', role: 'alert' }, said),
    wallpaper && h('div', { class: 'how-much' }, much('dim'), much('blur')))
}

/** The part of the menu where the look is chosen. */
export function looks() {
  if (!chosen()) return null
  dress()
  const { theme, when, themes, skins: made } = chosen()
  return h('div', { class: 'looks-of-it' },
    h('div', { class: 'several', role: 'radiogroup', 'aria-label': say('desk.light') }, ...Object.entries(WHENS).map(([value, key]) =>
      h('label', { class: 'opt', 'data-pen': 'ring' }, h('input', { type: 'radio', name: 'light', value, checked: when === value, onchange: () => send({ when: value }) }), h('span', {}, say(key))))),
    made.length > 1 && skins(),
    h('div', { class: 'themes', role: 'radiogroup', 'aria-label': say('themes.themes') }, ...themes.map(piece), piece('own')),
    theme === 'own' && wells(),
    behind())
}
