import { h } from '../dom.js'
import { ask, say } from '../server.js'
import { desk, show } from '../state.js'
import { icon } from '../icons.js'
import { original } from '../drawers/tiles.js'

const press = (words, given) => h('button', { type: 'button', ...given }, words)
const BETWEEN = 250

/** All pictures on one grid: with a heart, by what drew them, and several at once. */
export function gallery() {
  let liked = null, model = '', style = '', used = { models: [], styles: [] }, picks = null
  const only = async on => { liked = on ? (await ask('list_hearts')).result?.files ?? [] : null } // eslint-disable-line own/heard -- no pictures with a heart are shown, and the button beside it shows all again
  const narrows = (words, all, now, choose) => all.length > 1 && h('span', { class: 'choose' }, h('select', { 'aria-label': words, onchange: event => choose(event.target.value) },
    h('option', { value: '' }, words), ...all.map(({ id, name, count }) => h('option', { value: id, selected: id === now }, `${name}  ${count}`))), icon('more'))

  function chosen(api) {
    const all = [...picks.values()]
    return [h('span', { class: 'count' }, say('shelves.picked', { count: all.length })), h('div', { class: 'row' },
      press(say('batch.save'), { disabled: !all.length, onclick: () => save(all) }),
      press(say('drawers.put_away'), { disabled: !all.length, onclick: () => putAway(all, api) }),
      press(say('shelves.done'), { class: 'quiet', onclick: () => { picks = null; api.foot(); api.again() } }))]
  }

  async function save(all) {
    for (const one of all) {
      h('a', { href: original(one), download: one.file.split(/[\\/]/).at(-1) }).click()
      await new Promise(done => setTimeout(done, BETWEEN))
    }
  }

  /** What still lies on a sheet stays until the person says so once more. */
  async function putAway(all, api, anyway = false) {
    const stays = [], gone = []
    for (const one of all) {
      const answer = await ask('use_thing', { id: one.id, do: 'put_away', anyway })
      if (answer.ok) gone.push({ ...answer.result, one })
      else if (answer.trouble.code === 'still_in_use') stays.push(one)
      else return api.wrong(answer.trouble)
    }
    for (const { one } of gone) picks.delete(one.id)
    await api.load()
    api.foot(...stays.length ? [h('span', {}, say('shelves.in_use', { count: stays.length })), h('div', { class: 'row' }, press(say('shelves.anyway'), { onclick: () => putAway(stays, api, true) }), press(say('shelves.keep'), { class: 'quiet', onclick: () => api.foot(...chosen(api)) }))]
      : [h('span', { class: 'count' }, say('shelves.gone', { count: gone.length })), h('div', { class: 'row' }, press(say('shelves.back'), { onclick: () => bringBack(gone, api) }), press(say('shelves.done'), { class: 'quiet', onclick: () => { picks = null; api.foot(); api.again() } }))])
  }

  async function bringBack(gone, api) {
    for (const { away } of gone) {
      const answer = await ask('use_thing', { id: away, do: 'bring_back' })
      if (!answer.ok) return api.wrong(answer.trouble)
    }
    await api.load()
    api.foot(...chosen(api))
  }

  return {
    title: say('desk.mine'),
    asks: () => ({ ...liked && { among: liked, narrow: true }, ...model && { model_file: model }, ...style && { style_file: style } }),
    hears: ({ used: told }) => { if (told) used = told },
    picked: item => picks ? picks.has(item.id) : null,
    picks(item, api) {
      if (!picks) return false
      picks.has(item.id) ? picks.delete(item.id) : picks.set(item.id, item)
      api.foot(...chosen(api))
      return true
    },
    tools: api => [
      h('div', { class: 'which', role: 'group' },
        press(say('feed.all'), { class: 'quiet', 'aria-pressed': String(!liked), onclick: async () => { await only(false); api.begin() } }),
        desk.offers.has('list_hearts') && press(say('feed.liked'), { class: 'quiet', 'aria-pressed': String(Boolean(liked)), onclick: async () => { await only(true); api.begin() } })),
      narrows(say('desk.shelves.models'), used.models, model, id => { model = id; api.begin() }),
      narrows(say('desk.shelves.styles'), used.styles, style, id => { style = id; api.begin() }),
      !picks && press(say('shelves.pick'), { class: 'quiet', onclick: () => { picks = new Map(); api.foot(...chosen(api)); api.again() } }),
      desk.sheets?.length > 0 && press(say('shelves.sheets'), { class: 'quiet', onclick: () => { api.close(); Object.assign(desk, { open: 'mine', menu: '' }); show() } })
    ]
  }
}
