const style = document.head.appendChild(document.createElement('style'))
const FILLED = '--input: var(--ul-you); --secondary: var(--ul-you); --component-node-widget-background: var(--ul-you); --node-foreground: var(--ul-youink); --foreground: var(--ul-youink); --muted-foreground: var(--ul-youink);'
const EDGED = 'box-shadow: inset 5px 0 var(--ul-you);'

/** A setting turns yellow as a whole; a text gets a yellow edge, because a page of yellow drowns the words. */
export function markYellow(places) {
  const box = ([node, name]) => `:root[data-underlight] .lg-node[data-node-id="${node}"] [data-widget-name="${name}"]`
  style.textContent = places.map(place => `${box(place)}:not(:has(textarea)) { ${FILLED} } ${box(place)} textarea { ${EDGED} }`).join('\n')
}
