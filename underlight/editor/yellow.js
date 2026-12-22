const style = document.head.appendChild(document.createElement('style'))

export function markYellow(places) {
  const boxes = places.map(([node, name]) => `:root[data-underlight] .lg-node[data-node-id="${node}"] [data-widget-name="${name}"]`)
  style.textContent = boxes.length ? `${boxes.join(', ')} { --input: var(--ul-you); --secondary: var(--ul-you); --component-node-widget-background: var(--ul-you); --node-foreground: var(--ul-youink); --foreground: var(--ul-youink); --muted-foreground: var(--ul-youink); }` : ''
}
