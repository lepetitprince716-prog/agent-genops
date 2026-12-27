import { act, sendOrKeep } from '../actions.js'
import { ask, say, spoken } from '../server.js'
import { desk, nameOf, show } from '../state.js'
import { begun } from '../begun.js'
import { cardOf, take, takeWhenDone } from '../taking.js'
import { saving } from './saving.js'

function put(on) {
  desk.savingOn = on
  show()
}

export function savingOver(version, picture) {
  const which = { sheet: desk.sheet.id, version: version.id }, work = begun(`savingOn ${desk.entry}`, nameOf(which.sheet, which.version))
  let { had } = work, now = had

  async function look({ place, at, hands }) {
    if (place && had) { at ??= place === had.place ? had.at : undefined; had = null }
    if (place) work.keep(now = { place, at, hands })
    const seen = await act('show_save', { ...which, place, ...at && { at } })
    return seen?.only_places && had && (seen.places ?? []).concat(seen.things ?? []).some(({ id }) => id === had.place) ? { ...seen, place: had.place } : seen
  }
  return saving({
    picture, ratio: version.width / version.height || 1, say, language: spoken(), away: () => put(''), name: cardOf('savingOn')?.name ?? say('desk.save'), printing: desk.entry === 'to_print',
    look, hands: had?.hands ?? [],
    keep: given => act('save_as', { ...which, ...given }),
    reveal: file => act('show_saved', { file }),
    async enlarge(card) {
      const back = desk.entry, ways = await ask('ways_to_enlarge', which) // eslint-disable-line own/heard -- the drawing that follows says what is wrong
      if (ways.result?.small_faces) return take(card) // there it is told, with the way to mend them first
      const larger = await sendOrKeep('draw', { idea: version.idea, card, sheet: which.sheet, settings: { picture: version.id } })
      // the same print goes on with the larger picture
      const print = now
      if (larger) takeWhenDone(back, larger, version => begun(`savingOn ${back}`, nameOf(larger.sheet, version.id)).keep(print))
    }
  })
}
