import { h } from './dom.js'
import { ask, say, told } from './server.js'
import { take } from './taking.js'

/** What draws on somebody else's computer and costs money there. It lies below everything else and does nothing until it is switched on. */
export function services(close) {
  const place = h('li', { class: 'services', hidden: true })
  const lay = (addons, wrong = '') => {
    place.hidden = !addons.length
    place.replaceChildren(h('h3', {}, say('addons.title')), h('p', {}, say('addons.about')), ...addons.map(one), ...wrong ? [h('p', { role: 'alert' }, wrong)] : [])
  }
  const look = async (wrong = '') => { const answer = await ask('list_addons'); if (answer.ok) lay(answer.result.addons, wrong) } // eslint-disable-line own/heard -- the settings stand without the services
  const press = async (event, name, given) => {
    event.target.disabled = true
    const answer = await ask(name, given)
    await look(answer.ok ? '' : told(answer.trouble).say)
    place.querySelector(`[data-of="${given.addon}"]`)?.focus()
  }
  const one = addon => h('div', { class: 'service' },
    h('h3', {}, addon.name), h('p', {}, addon.line),
    addon.keeps && h('p', { class: 'soft' }, addon.keeps),
    h('div', { class: 'row' },
      h('button', { type: 'button', 'data-of': addon.id, 'aria-pressed': String(addon.on), onclick: event => press(event, 'switch_addon', { addon: addon.id, on: !addon.on }) }, say(addon.on ? 'addons.off' : 'addons.on')),
      addon.on && addon.cards.map(card => h('button', { type: 'button', class: 'main', onclick: () => { close(); take(card) } }, say('addons.use'))),
      addon.keeps && h('button', { type: 'button', class: 'quiet', onclick: event => press(event, 'forget_addon', { addon: addon.id }) }, say('addons.forget')),
      /^https:/.test(addon.terms) && h('a', { class: 'quiet button', href: addon.terms, target: '_blank', rel: 'noreferrer' }, say('addons.terms'))),
    addon.more && /^https:/.test(addon.more.page) && h('p', { class: 'soft' }, h('a', { href: addon.more.page, target: '_blank', rel: 'noreferrer' }, addon.more.say)))
  look()
  return place
}
