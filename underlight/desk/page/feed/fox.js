import { isGoing, desk, view } from '../state.js'
import { newest } from './feed.js'
import { isSaid } from '../at_feed.js'

/** A little fox looks over the upper edge of the slip: it reads along, shuts its eyes happily while pictures are on their way, and lets its ears hang when something went wrong. */
const drawn = document.createRange().createContextualFragment(`<svg class="fox" viewBox="0 0 104 66" aria-hidden="true">
  <g class="fox-tail"><path class="fox-fur" d="M84 66C100 62 103 44 93 32C91 41 84 44 80 52C78 58 80 63 84 66Z"/><path class="fox-cream" d="M99 47C101 41 98 36 93 32C92 37 89 40 86 43C91 42 96 43 99 47Z"/></g>
  <g class="fox-ear left"><path class="fox-fur" d="M15 42C10 27 11 12 17 4C27 9 35 18 40 30Z"/><path class="fox-dark" d="M12.6 21C12.6 14 14 8 17 4C22 6.500 26.500 10 30 14.200C24 13.500 17.500 16 12.600 21Z"/><path class="fox-cream" d="M19 34C17 27 17.500 21 20 17.500C25 20 29 24 32 29Z"/></g>
  <g class="fox-ear right"><path class="fox-fur" d="M73 42C78 27 77 12 71 4C61 9 53 18 48 30Z"/><path class="fox-dark" d="M75.400 21C75.400 14 74 8 71 4C66 6.500 61.500 10 58 14.200C64 13.500 70.500 16 75.400 21Z"/><path class="fox-cream" d="M69 34C71 27 70.500 21 68 17.500C63 20 59 24 56 29Z"/></g>
  <path class="fox-fur" d="M6 66C3 42 22 25 44 25C66 25 85 42 82 66Z"/>
  <path class="fox-cream" d="M6 66C5 55 13 48 24 50C34 52 41 58 44 66ZM82 66C83 55 75 48 64 50C54 52 47 58 44 66Z"/>
  <g class="fox-eyes"><ellipse cx="29" cy="48" rx="3.400" ry="4.600"/><ellipse cx="59" cy="48" rx="3.400" ry="4.600"/><circle class="fox-shine" cx="30.400" cy="46" r="1.300"/><circle class="fox-shine" cx="60.400" cy="46" r="1.300"/></g>
  <path class="fox-shut" d="M23.500 50C26 45.500 32 45.500 34.500 50M53.500 50C56 45.500 62 45.500 64.500 50"/>
  <path class="fox-nose" d="M40.600 55.500C42 54.200 46 54.200 47.400 55.500C47.400 57.600 45.400 59.300 44 59.300C42.600 59.300 40.600 57.600 40.600 55.500Z"/>
  <g class="fox-paws"><path class="fox-dark" d="M8 66C8 60.500 12 58 17 58C22 58 26 60.500 26 66C26 71.500 23 74.500 17 74.500C11 74.500 8 71.500 8 66Z"/><path class="fox-dark" d="M62 66C62 60.500 66 58 71 58C76 58 80 60.500 80 66C80 71.500 77 74.500 71 74.500C65 74.500 62 71.500 62 66Z"/><path class="fox-toes" d="M14 69.500V73M20 69.500V73M68 69.500V73M74 69.500V73"/></g>
</svg>`).firstElementChild

export const fox = () => drawn

view(() => {
  const its = newest()
  drawn.classList.toggle('glad', Boolean(its && isGoing(its)))
  drawn.classList.toggle('sorry', Boolean(desk.trouble || its?.trouble && !isGoing(its)))
  drawn.classList.toggle('reads', Boolean(desk.words) && !isSaid())
})
