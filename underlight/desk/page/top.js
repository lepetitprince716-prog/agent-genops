import { $, fill, h } from './dom.js'
import { say, spoken } from './server.js'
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

/** What draws, and how it draws: two places, and each opens at once as a page of its own. */
const SHELVES = [
  ['models', 'shelves', () => desk.offers.has('open_drawer') ? () => drawers('base') : desk.offers.has('list_models') && (() => openDrawer('models'))],
  ['styles', 'brush', () => desk.offers.has('open_drawer') ? () => drawers('style') : desk.offers.has('open_training') && (() => { location.href = '/underlight/training/' })]
]

const opt = (name, value, words, on, change) => h('label', { class: 'opt', 'data-pen': 'ring' }, h('input', { type: 'radio', name, value, checked: on, onchange: change }), h('span', { lang: value in LANGUAGES && value }, words))

/** The sheets that hang from the bar, one at a time. */
const opens = (name, label, ...inside) => h('button', { type: 'button', class: `act only opens-${name}`, 'aria-label': label, 'aria-expanded': String(desk.menu === name), 'aria-controls': name === 'look' ? 'menu' : name, onclick: () => { desk.menu = desk.menu === name ? '' : name; show() } }, ...inside)

const menu = () => h('div', { class: 'menu', id: 'menu' },
  h('div', { class: 'several', role: 'radiogroup', 'aria-label': say('desk.language') }, ...Object.entries(LANGUAGES).map(([language, name]) => opt('language', language, name, language === desk.language, () => choose({ language })))),
  placeChoice(opt),
  looks())

view(() => {
  document.body.dataset.depth = desk.depth
  fill($('bar'), [spoken(), desk.language, desk.firstStart, desk.opened, desk.open === 'mine', desk.connecting, desk.menu, desk.menu === 'look' && [lookKey(), place()], guest(), waiting(), came() && [came(), isComing(came())], [...desk.offers].length], () => [
    h('h1', {}, h('button', { type: 'button', class: 'home', onclick: home }, 'Underlight', h('span', {}, ' Sketchiii'))),
    desk.opened && !desk.firstStart && [
      act('pictures', say('desk.mine'), { class: 'mine', ...desk.offers.has('open_drawer') ? { 'aria-haspopup': 'dialog', onclick: () => { Object.assign(desk, { menu: '', open: '' }); show(); drawers('picture') } } : { 'aria-expanded': String(desk.open === 'mine'), onclick: () => openEnvelope('mine') } }),
      waiting() ? act('plug', asks(waiting()), { class: 'came', onclick: () => lookAtQuestion(waiting()) }) : act('plug', guest(), { class: isHere() ? 'ai' : '', 'aria-expanded': String(desk.connecting), onclick: () => { Object.assign(desk, { connecting: !desk.connecting, letterOut: false, turning: false, open: '', menu: '' }); show() } }),
      came() && act('image', say(isComing(came()) ? 'desk.came.drawing' : 'desk.came'), { class: 'came', onclick: () => lookAt(came()) })
    ],
    desk.opened && [
      ...SHELVES.map(([name, sign, opens]) => opens() && act(sign, say(`desk.shelves.${name}`), { class: `only opens-${name}`, 'aria-label': say(`desk.shelves.${name}`), 'aria-haspopup': 'dialog', onclick: () => { desk.menu = ''; show(); opens()() } })),
      opens('look', say('desk.set'), icon('look'), h('span', {}, say('desk.light')), icon('globe')),
      desk.menu === 'look' && menu()
    ]
  ].flat())
})

addEventListener('pointerdown', event => { if (desk.menu && !event.target.closest('.menu, .only')) { desk.menu = ''; show() } })
