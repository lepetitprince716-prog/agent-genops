import { $, fill, h } from './dom.js'
import { say } from './server.js'
import { desk, view } from './state.js'
import { choose } from './actions.js'
import { openDrawer } from './drawer.js'
import { drawers } from './wearing.js'

const LANGUAGES = { en: 'English', 'zh-Hans': '简体中文', 'zh-Hant': '繁體中文', ja: '日本語', ko: '한국어' }

view(() => {
  document.body.dataset.depth = desk.depth
  fill($('top'), [desk.language, desk.depth, desk.sheet?.id, desk.firstStart, [...desk.offers].length], () => [
    h('h1', {}, 'Underlight Sketchiii'),
    h('div', { class: 'switches' },
      !desk.firstStart && h('div', { class: 'depths', role: 'group', 'aria-label': say('desk.depth') },
        ...['first', 'more'].map(depth => h('button', { type: 'button', 'aria-pressed': String(desk.depth === depth), onclick: () => choose({ depth }) }, say(`desk.depth.${depth}`))),
        h('a', { href: `/${desk.sheet ? `?underlight=${desk.sheet.id}` : ''}`, target: 'underlight-editor' }, say('desk.depth.all'))),
      h('select', { 'aria-label': say('desk.language'), onchange: event => choose({ language: event.target.value }) },
        ...Object.entries(LANGUAGES).map(([language, name]) => h('option', { value: language, selected: language === desk.language }, name)))),
    desk.depth === 'more' && !desk.firstStart && h('div', { class: 'more' },
      ...(desk.offers.has('open_drawer') ? ['style', 'base', 'picture'] : []).map(on => h('button', { type: 'button', id: `open-${on}`, onclick: () => drawers(on) }, say(`drawers.${on}`))),
      desk.offers.has('list_models') && h('button', { type: 'button', onclick: () => openDrawer('models') }, say('desk.title.models')),
      desk.offers.has('check_computer') && h('button', { type: 'button', onclick: () => openDrawer('computer') }, say('desk.title.computer')),
      desk.offers.has('list_packs') && h('button', { type: 'button', onclick: () => openDrawer('packs') }, say('desk.title.packs')))
  ])
})
