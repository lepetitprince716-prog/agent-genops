import { $, fill, h } from './dom.js'
import { known, say, spoken } from './server.js'
import { desk, show, view } from './state.js'
import { came, choose, isComing, lookAt, home } from './actions.js'
import { openDrawer } from './drawer.js'
import { openEnvelope } from './envelopes.js'
import { icon } from './icons.js'
import { act } from './sign.js'
import { asks, guest, isHere, lookAtQuestion, waiting } from './guest.js'
import { drawers } from './wearing.js'
import { lookKey, looks } from './themes/chooser.js'
import { place, placeChoice } from './placing/placing.js'

const LANGUAGES = { en: 'English', 'zh-Hans': '简体中文', 'zh-Hant': '繁體中文', ja: '日本語', ko: '한국어' }

const drawer = on => desk.offers.has('open_drawer') && [say(`drawers.${on}`), { onclick: () => drawers(on) }]
/** What draws, and how it draws: two places, and each opens only what belongs to it. */
const DOORS = {
  models: () => [
    drawer('base'),
    desk.offers.has('list_models') && [say('desk.title.models'), { onclick: () => openDrawer('models') }],
    desk.offers.has('list_packs') && drawer('pack'),
    desk.offers.has('check_computer') && [say('desk.title.computer'), { onclick: () => openDrawer('computer') }]
  ],
  styles: () => [
    drawer('style'),
    desk.offers.has('open_training') && known('training.title.page') && [say('training.title.page'), { href: '/underlight/training/', id: 'open-training' }]
  ]
}
const doors = name => DOORS[name]().filter(Boolean)

const opt = (name, value, words, on, change) => h('label', { class: 'opt', 'data-pen': 'ring' }, h('input', { type: 'radio', name, value, checked: on, onchange: change }), h('span', { lang: value in LANGUAGES && value }, words))

/** The sheets that hang from the bar, one at a time. */
const opens = (name, label, ...inside) => h('button', { type: 'button', class: `act only opens-${name}`, 'aria-label': label, 'aria-expanded': String(desk.menu === name), 'aria-controls': name === 'look' ? 'menu' : name, onclick: () => { desk.menu = desk.menu === name ? '' : name; show() } }, ...inside)

const menu = () => h('div', { class: 'menu', id: 'menu' },
  h('div', { class: 'several', role: 'radiogroup', 'aria-label': say('desk.language') }, ...Object.entries(LANGUAGES).map(([language, name]) => opt('language', language, name, language === desk.language, () => choose({ language })))),
  placeChoice(opt),
  looks())

const shelves = name => h('div', { class: 'menu', id: name },
  h('div', { class: 'doors' }, ...doors(name).map(([words, given]) => h(given.href ? 'a' : 'button', { ...(!given.href && { type: 'button' }), ...given, class: 'act', ...(given.onclick && { onclick: () => { desk.menu = ''; show(); given.onclick() } }) }, h('span', {}, words)))))

view(() => {
  document.body.dataset.depth = desk.depth
  fill($('bar'), [spoken(), desk.language, desk.firstStart, desk.opened, desk.open === 'mine', desk.connecting, desk.menu, desk.menu === 'look' && [lookKey(), place()], guest(), waiting(), came() && [came(), isComing(came())], [...desk.offers].length], () => [
    h('h1', {}, h('button', { type: 'button', class: 'home', onclick: home }, 'Underlight', h('span', {}, ' Sketchiii'))),
    desk.opened && !desk.firstStart && [
      act('pictures', say('desk.mine'), { class: 'mine', 'aria-expanded': String(desk.open === 'mine'), onclick: () => openEnvelope('mine') }),
      waiting() ? act('plug', asks(waiting()), { class: 'came', onclick: () => lookAtQuestion(waiting()) }) : act('plug', guest(), { class: isHere() ? 'ai' : '', 'aria-expanded': String(desk.connecting), onclick: () => { Object.assign(desk, { connecting: !desk.connecting, letterOut: false, turning: false, open: '', menu: '' }); show() } }),
      came() && act('image', say(isComing(came()) ? 'desk.came.drawing' : 'desk.came'), { class: 'came', onclick: () => lookAt(came()) })
    ],
    desk.opened && [
      ...[['models', 'shelves'], ['styles', 'brush']].flatMap(([name, sign]) => doors(name).length > 0 && [opens(name, say(`desk.shelves.${name}`), icon(sign), h('span', {}, say(`desk.shelves.${name}`))), desk.menu === name && shelves(name)]),
      opens('look', say('desk.set'), icon('look'), h('span', {}, say('desk.light')), icon('globe')),
      desk.menu === 'look' && menu()
    ]
  ].flat())
})

addEventListener('pointerdown', event => { if (desk.menu && !event.target.closest('.menu, .only')) { desk.menu = ''; show() } })
