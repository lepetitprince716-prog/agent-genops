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

const LANGUAGES = { en: 'English', 'zh-Hans': '简体中文', 'zh-Hant': '繁體中文', ja: '日本語', ko: '한국어' }
const lit = () => document.documentElement.classList.contains('lit')

function shine(on) {
  document.documentElement.classList.toggle('lit', on)
  localStorage.setItem('underlight-light', on ? 'lit' : 'night')
  show()
}

const doors = () => [
  desk.offers.has('open_drawer') && ['style', 'base', 'picture', ...(desk.offers.has('list_packs') ? ['pack'] : [])].map(on => ['more', say(`drawers.${on}`), { onclick: () => drawers(on) }]),
  desk.offers.has('list_models') && [['save', say('desk.title.models'), { onclick: () => openDrawer('models') }]],
  desk.offers.has('check_computer') && [['tune', say('desk.title.computer'), { onclick: () => openDrawer('computer') }]],
  desk.offers.has('open_training') && known('training.title.page') && [['pen', say('training.title.page'), { href: '/underlight/training/', id: 'open-training' }]]
].filter(Boolean).flat()

const opt = (name, value, words, on, change) => h('label', { class: 'opt', 'data-pen': 'ring' }, h('input', { type: 'radio', name, value, checked: on, onchange: change }), h('span', { lang: value in LANGUAGES && value }, words))

const menu = () => h('div', { class: 'menu', id: 'menu' },
  h('div', { class: 'several', role: 'radiogroup', 'aria-label': say('desk.language') }, ...Object.entries(LANGUAGES).map(([language, name]) => opt('language', language, name, language === desk.language, () => choose({ language })))),
  h('div', { class: 'several', role: 'radiogroup', 'aria-label': say('desk.light') }, opt('light', 'night', say('desk.light.night'), !lit(), () => shine(false)), opt('light', 'lit', say('desk.light.lit'), lit(), () => shine(true))),
  h('div', { class: 'doors' }, ...doors().map(([, words, given]) => h(given.href ? 'a' : 'button', { ...(!given.href && { type: 'button' }), ...given, class: 'act', ...(given.onclick && { onclick: () => { desk.menu = false; show(); given.onclick() } }) }, h('span', {}, words)))))

view(() => {
  document.body.dataset.depth = desk.depth
  fill($('bar'), [spoken(), desk.language, desk.firstStart, desk.opened, desk.open === 'mine', desk.connecting, desk.menu, lit(), guest(), waiting(), came() && [came(), isComing(came())], [...desk.offers].length], () => [
    h('h1', {}, h('button', { type: 'button', class: 'home', onclick: home }, 'Underlight', h('span', {}, ' Sketchiii'))),
    desk.opened && !desk.firstStart && [
      act('pictures', say('desk.mine'), { class: 'mine', 'aria-expanded': String(desk.open === 'mine'), onclick: () => openEnvelope('mine') }),
      waiting() ? act('plug', asks(waiting()), { class: 'came', onclick: () => lookAtQuestion(waiting()) }) : act('plug', guest(), { class: isHere() ? 'ai' : '', 'aria-expanded': String(desk.connecting), onclick: () => { Object.assign(desk, { connecting: !desk.connecting, letterOut: false, turning: false, open: '', menu: false }); show() } }),
      came() && act('image', say(isComing(came()) ? 'desk.came.drawing' : 'desk.came'), { class: 'came', onclick: () => lookAt(came()) })
    ],
    desk.opened && [h('button', { type: 'button', class: 'act only', 'aria-label': say('desk.set'), 'aria-expanded': String(desk.menu), 'aria-controls': 'menu', onclick: () => { desk.menu = !desk.menu; show() } }, icon('globe')), desk.menu && menu()]
  ].flat())
})

addEventListener('pointerdown', event => { if (desk.menu && !event.target.closest('#menu, .only')) { desk.menu = false; show() } })
