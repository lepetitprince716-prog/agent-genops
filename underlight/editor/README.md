# editor: our sheets inside ComfyUI

`/?underlight=<sheet>` opens the version on top, with its picture. Run puts the new picture on the same sheet, and the page and the chat see it at once.

| File | What it does |
|---|---|
| `underlight.js` | the way in: settings, tabs, Run |
| `sheet.js` | opens a sheet, adds kind and pace to its card, marks changes, follows the sheet |
| `table.js` | which sheets stand in front, what each is for, and changes that must not mark the file |
| `moment.js` | what is happening on the sheet in front: at rest, drawing, done, broken |
| `own.js` | a control of ours on a sheet or in its head |
| `settle.js` | hides a sheet until its sizes are right and keeps the file unmarked |
| `place.js`, `pane.js` | the view when a sheet opens; whether the window is a narrow one beside a chat |
| `lamp.js`, `lamp.css` | which one sheet is lit, the light under it, and the side it comes from on all others |
| `look.js`, `palette.js`, `skins.js` | the look: dark room, lit table |
| `paper.css`, `quiet.css`, `hand.css` | the sheets, ComfyUI's own bars, what one writes and presses |
| `drawing-paper.js`, `pencil.js` | the ruled paper where a picture will come, and a pencil line for anybody |
| `plain.js`, `plain.css` | whether this page of ComfyUI can carry the look. If not, a sheet appears in ComfyUI's own |
| `from_picture.js`, `oklab.js` | a skin from the picture on the sheet |
| `slip.js`, `yellow.js` | a note with ways out, and yellow for what the person changed |
| `lay_again.js`, `drawers.js` | belong to `canvas` and `drawers` |
| `ruler/` | measures an open workflow against the look we want |

## Building on a sheet

A script of yours takes what it needs from these three and never asks ComfyUI itself. All of it is silent for files that are not ours.

`table.js`

- `standing(act)`: `act(sheets, why)` is called when all sheets have come to rest, while they are still hidden. What it adds is neither seen appearing nor counted as a change, and it may return a promise. `why` is `open`, `tab` (back from another file), `level` (in or out) or `window` (another size; this time in full view). When our file leaves the front it is called with no sheets and `left`: put back what you hid. It returns a function that ends it.
- `sheets()`: `[{ node, element, role }]` of the level in front. `role` is `writes`, `gives`, `given`, `numbers` or `step`; a card of a recipe may say its own with `"role"`. `element` is missing while ComfyUI draws its old nodes.
- `quietly(act)`: any other change of ours, for example after a run. The file stays unmarked if it was, and nothing is added to undo. `act` has to be done when it returns.
- `sheetAt(path)`: the sheet in front in which the node `2:2105:2021` works.

`moment.js`

- `moment()`: `{ phase, at, share, left, preview }`. `phase` is `rest`, `drawing`, `done` or `broken`, `at` the path of the node at work, `share` 0 to 1, `left` whole seconds, or null when this computer has not drawn it before or it takes longer than last time. `preview` is an address for an image, or empty. A run started here, on the page or in a chat looks the same, only `at` is empty when it was not started here.
- `follow(act)`: `act(moment)` now and at every change, also when another file comes to the front.

`own.js`

- `own(node, name, element, { head, grow, over })`: puts an element on a sheet, below what is there, with `grow` in all the height that is left, with `head` at the right of the title, with `over` over the whole sheet below its head, where it takes no room and lets clicks through. It returns a function that takes it away. Call it in `standing`: calling it again with the same element does nothing, and a file that was undone or opened again has new nodes.

```js
import { app } from '/scripts/app.js'
import { own } from './own.js'
import { follow } from './moment.js'
import { standing } from './table.js'

const button = document.createElement('button')
button.addEventListener('click', () => app.queuePrompt(0))
follow(({ phase, left }) => { button.textContent = phase === 'drawing' ? (left ? `${left} s` : '...') : 'Draw' })
standing(sheets => {
  const writes = sheets.find(sheet => sheet.role === 'writes')
  if (writes) own(writes.node, 'go', button)
})
```

For a style sheet: `data-ul-role` and `data-ul-lit` on `.lg-node`; `data-ul-phase`, `data-ul-pane` (960 px wide or less) and `data-ul-inside` (the name of the opened sheet) on `<html>`. All five are gone when a file of somebody else is in front.

### Colours on a sheet

Take these, never a colour of your own. They change by themselves when the sheet comes onto the lamp, in every skin, and they are set on every `.lg-node`.

| Name | For |
|---|---|
| `--ul-text`, `--ul-quiet` | words, quiet words |
| `--ul-paper`, `--ul-field` | the paper, a field on it |
| `--ul-mark`, `--ul-tick` | a pencil line or ring, the ticks of a ruler |
| `--ul-yellow` with `--ul-youink` | what the person wrote or chose, and the ink on it |
| `--ul-key` with `--ul-keytext` | the one button |
| `--ul-wrong` with `--ul-wrongink` | trouble |
| `--ul-on` | 0 off the lamp, 1 on it, a number for `calc()` |

For the table: `--ul-arrow`, `--ul-arrowlit`, `--ul-run`, `--ul-ground`, `--ul-shadow`. A new colour goes into both skins in `skins.js` and into `from_picture.js`; `test_look.py` says which is missing or cannot be read. `ruled(from, to, { width, shake, seed })` in `pencil.js` gives a pencil line as the `d` of a filled path. The head of a sheet is 52 px: 24 px of paper with the holes above ComfyUI's node, 28 px of title. The margin of the title is 24 px.

### What it leans on in ComfyUI, and what happens without it

| Name | Without it |
|---|---|
| `afterConfigureGraph` is waited for before the note of the file is taken | a dot in the tab, sheets jump once |
| `afterLoadGraph` when one comes back to a tab, `{ graph }` as argument of the hooks | the look of the last file stays until the next one is loaded |
| `workflow.activeWorkflow.changeTracker`: `captureCanvasState`, `reset`, `activeState` | a dot in the tab after a look inside or a run |
| `litegraph:set-graph` | `standing` is not called when one goes in or out |
| `[data-testid=transform-pane]`, `#graph-canvas` | sheets are seen settling |
| `api.queuePrompt`, replaced while a file of ours is in front | a run started here is known only from the desk, without `at` |
| `.lg-node[data-node-id]` | no roles, no lamp, no heads |
| `data-part` of `node-frame`, `node-body`, `node-header-row`, `node-title`, `node-collapse-button` | the look is not worn at all, or the title loses its lettering and its margin |
| `data-part=node-slots`, `slot-label`, `.image-preview` | the picture keeps ComfyUI's margin and the names of the dots |
| `node-state-outline-overlay`, `data-error` | the red frame and the selection leave out the upper edge of the paper |
| `--node`, `--node-foreground`, `--foreground`, `--muted-foreground`, `--secondary`, `--input` | ComfyUI's colours on our paper |
| `queue-button`, `queue-mode-menu-trigger`, `actionbar-panel`, `topbar-workflow-tabs` | louder bars |

## The ruler

`python underlight/editor/ruler/ruler.py --tools <folder with puppeteer-core> --out <folder> --picture <a PNG> text_to_picture:anima film.json` tells how far a workflow is from the look we want. It opens cards of ours (`card:choice`, `card:choice:pace`) and files in the editor of a running ComfyUI (`--url`), goes into every level, and writes a picture of each, a JSON and a short table where a missed goal says `(no)`. Leave `--picture` out to see the workflow before its first run. A sheet that shows a clip stays empty either way. `--beside film.make-it-move=wanted.png` puts a level beside a picture of the aim. `--window 760x920` measures in a smaller window than 1680x960. The goals are one table at the top of `ruler/judge.py`; the names the ruler looks for in ComfyUI's page stand at the top of `ruler/reader.mjs` and may move with an update. Paper that waits for a picture counts as a picture when its element carries `data-underlight-picture`. Lines are read from `link.path`, so whoever draws them must keep setting it.

## Rules

- The person's settings are never written. New nodes are switched on in the memory of this browser tab while a sheet of ours is open, and go back with it.
- Another tab of theirs looks as they left it. "Dress all of ComfyUI like the desk" in ComfyUI's settings is their choice.
- Yellow means "you changed this". Nothing else is yellow but Run.
- `python check.py cards editor` tests this folder.

## What bites

- The page of ComfyUI 0.46 has no `data-part` names, so sheets stay plain there and work the same. When the look needs something new of the page, add it to `PARTS` in `plain.js`.
- A control with `own` on a sheet that shows a picture makes ComfyUI give the sheet 232 px more until its height is fixed. One in the head does not.
- `standing` waits for each `act`, so a slow one keeps the sheet hidden, at most three seconds.
- ComfyUI shows a dot in the tab of every file that was never saved. That one does not mean "changed".
- ComfyUI loads every `.js` here for everybody, also for those who never open a sheet. Keep the top of a file light, and fetch nothing from outside.
- ComfyUI restores the tabs of last time after `setup`. A sheet opened before `workflow.tabsRestored` lands under them.
- ComfyUI rolls a new seed right after a run. Then the sheet no longer says what made its picture, so a sheet opens with that switched off. Run without a change rolls one beforehand.
- When the person switches back to the old nodes, a sheet still works and keeps its colours, wires and words. The peg holes, the lettering, the yellow marks and the glow need the new ones.
- `node_title_color` and the wire colours live in the canvas, not in CSS. `look.js` writes down what was there and puts it back.
