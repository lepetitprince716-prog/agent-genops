import { ask, hear, told } from './server.js'
import { desk, view } from './state.js'

/** The desk hears what lies open here and what the page says about it, so that an AI speaks of what the person sees. The name is the one ComfyUI gave this page's connection. */
let page = '', last = ''

function tell(again = false) {
  if (!page || !desk.opened) return
  const trouble = desk.trouble && told(desk.trouble)
  const buttons = (trouble?.repairs ?? []).filter(repair => desk.offers.has(repair.do)).map(repair => ({ do: repair.do, with: repair.with, say: repair.say }))
  const now = JSON.stringify({ page, sheet: desk.sheet?.id ?? '', says: trouble?.say ?? '', buttons })
  if (now === last && !again) return
  last = now
  ask('page_shows', JSON.parse(now)) // eslint-disable-line own/heard -- for the AI only, and the next change sends it again
}

hear('name', name => { page = name; tell(true) })
view(() => tell())
addEventListener('focus', () => tell(true))
