import { $, fill, h } from './dom.js'
import { spoken } from './server.js'
import { desk, top, view } from './state.js'
import { laid, offer } from './envelopes.js'
import { askedBy, question, questionKey } from './guest.js'
import { becomes, isOwn, paperNote } from './own.js'
import { trail, wayKey } from './way.js'
import { compared } from './rulers.js'


const place = $('beside'), phone = matchMedia('(max-width: 560px)')
const sheet = (kind, inside, given = {}) => h('section', { class: `sheet ${kind}`, ...given }, h('div', { class: 'paper' }), inside)

const lifted = () => desk.workflows?.carried() || paperNote()

/** What lies beside a tall picture: what an AI asks, what an own picture can become, or the way it came. A wide one leaves no room for it. */
view(() => {
  const version = top(), asked = question(), has = document.body.classList
  const free = version && has.contains('tall') && !has.contains('flat') && !desk.open && !desk.turning && !desk.connecting && !desk.hand && !has.contains('circling')
  const kind = has.contains('paired') ? 'pair' : !free ? '' : asked ? 'asks' : isOwn(version) && !desk.sheet.versions.some(other => other.card && other.picture) ? 'own' : desk.sheet.versions.filter(other => other.picture).length > 1 ? 'way' : ''
  place.hidden = !kind
  for (const one of ['asks', 'own', 'way']) has.toggle(one, kind === one)
  has.toggle('flanked', Boolean(kind) && kind !== 'pair')
  if (['way', 'asks'].includes(kind) && phone.matches) has.add('held')
  fill(place, kind === 'pair' ? kind : kind && [spoken(), kind, version.id, kind === 'asks' ? questionKey(asked) : kind === 'way' ? wayKey() : [becomes(), desk.carries?.sheet, desk.offered]], () => kind === 'pair' ? sheet('compared', compared) : kind === 'asks' ? sheet('note', askedBy(asked), { 'data-lamp': '.9' })
    : kind === 'own' ? [lifted() && sheet('lifted', lifted()), ...desk.offered ? [offer(desk.offered, () => desk.next.trim()), ...becomes().filter(card => card !== desk.offered).slice(0, 2).map(laid)] : becomes().map(laid)]
      : kind === 'way' ? sheet('goes', trail()) : [])
  if (kind === 'way') place.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest' })
})
