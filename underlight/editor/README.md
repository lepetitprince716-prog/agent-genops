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
| `plan.js` | how large each sheet is and where it lies, from what each needs and the room there is. Only numbers |
| `place.js` | measures the sheets, lays them by the plan and brings them into view |
| `places.js` | the places the file keeps, and what the person arranged |
| `pane.js` | a narrow window beside a chat: ComfyUI's bars away, a way out and a way to draw at the top |
| `lamp.js`, `lamp.css` | which one sheet is lit (beside a chat the one with the rulers), the light under it, and the side it comes from on all others |
| `arrows.js`, `ways.js`, `drawing.css` | one arrow between two sheets instead of ComfyUI's lines, and dots only where one points or pulls |
| `inside.js`, `inside.css` | an opened sheet: its ground and tabs, the way further in, the values that reach each part, the pictures that go in and come out |
| `developing.js`, `stages.js`, `drawing.css` | the picture that comes up on its sheet, the pencil line over it, the seconds, and the picture before |
| `look.js`, `palette.js`, `skins.js` | the look: dark room, lit table |
| `paper.css`, `quiet.css`, `hand.css` | the sheets, ComfyUI's own bars, what one writes and presses |
| `drawing-paper.js`, `pencil.js` | the ruled paper where a picture will come, and a pencil line for anybody |
| `plain.js`, `plain.css` | whether this page of ComfyUI can carry the look. If not, a sheet appears in ComfyUI's own |
| `from_picture.js`, `oklab.js` | a skin from the picture on the sheet |
| `said.js` | what is written on the sheet one writes on, and `heed(act)`: something on it has changed, whoever changed it |
| `words.js`, `choices.js`, `go.js`, `head.js` | the slip and the prompt, the shapes, the one button, the words in the heads and the line of values |
| `trouble.js` | a missing model, a download, a picture that failed: one line above the button, with its repair |
| `slip.js`, `yellow.js` | a note under the slip with ways out, the letter for an AI and its answer, and yellow for what the person changed |
| `live.js` | what the person or an AI turns, before it is drawn: `values`, `turn`, `heed`, `layOut`; a new version joins with it. Laying a sheet anew takes the cursor away, so it waits until the field is left; `came()` tells the head that something waits, and `beforeDrawing()` takes it along |
| `lamps.js` | the twelve rows of the light card as one or two lamps, and back |
| `rulers.js`, `rulers.css` | what one turns: the door of `/underlight/page/knobs/` to a sheet in ComfyUI. Its panel stands at the foot in place of ComfyUI's rows |
| `aside.js` | the fields that are no setting of the card. While there are rulers they wait in the list of other settings, and a touch lays them on their sheet |
| `before.js` | the picture before, under the rulers where there is room, else as a strip under the new one |
| `reach.js` | in a low window the row with the one button comes up over the rulers, so that it is always in view |
| `tried.js` | five values of one setting as a strip over the whole table while they are the newest version |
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

- `own(node, name, element, { head, grow, over, label })`: puts an element on a sheet, which ComfyUI calls `label` to a person, below what is there, with `grow` in all the height that is left, with `head` at the right of the title, with `over` over the whole sheet below its head, where it takes no room and lets clicks through. It returns a function that takes it away. Call it in `standing`: calling it again with the same element does nothing, and a file that was undone or opened again has new nodes.

`developing.js`

- `steps()`: the small pictures of the last run of the sheet in front, `Map(path of the node, [{ share, picture }])`, at most twenty for each node. `picture` is a Blob: make an address of it when you show it, and give that back.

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

For a style sheet: `data-ul-role` and `data-ul-lit` on `.lg-node`; `data-ul-phase`, `data-ul-pane` (1100 px wide or less) and `data-ul-inside` (the name of the opened sheet), `data-ul-values` (the values are open) and `data-ul-knobs` (our rulers stand) on `<html>`; `data-ul-developing` on the sheet whose picture is being drawn. All of them are gone when a file of somebody else is in front.

## What one writes and presses

- **One button.** `next()` in `go.js` is the whole of it: what it says and what it does come from the same place, in this order: stop, get what is missing, the way out of a note, draw. A new state is a line there. A card without words has it on the sheet with its values.
- **One name for one thing.** The button and the heads say the page's own words (`desk.draw`, `card.circle_it.name`). When the page renames one, `test_hand.py` says so.
- **Idea and prompt.** `idea` is the person's sentence, `prompt` the text the model gets. As long as nobody wrote a prompt, the sentence stands in it, between what the model wants around it (`lead`). When the sentence changes after a prompt was written, the prompt goes to `older`, struck out and not sent. `wrote` is the prompt before words in it were changed by hand. All of it is in `extra.underlight`, so undo and a saved file have it.
- **ComfyUI's text field is covered, never changed.** Without our script it is back. A value is given with `turn`, as a hand would.
- **The yellow stroke** is a second layer with the same letters. Both layers take their font from one rule in `hand.css`; when they do not agree on the height, the stroke is left out.
- **The values.** Our rulers, only while `data-ul-values` is on `<html>` (the word in the head switches it, and what an AI lays out opens them). They write into ComfyUI's own fields, wherever those are, and say nothing of a value that has no field in this file. ComfyUI's rows for the same values are away as soon as the rulers could stand, on every sheet of the table; where there are none, or for a value they do not know, the rows are there, two beside each other.
- **What lies outside changes the file later.** While the rulers stand, laying out others changes only the panel. Which fields ComfyUI shows outside follows when the sheet is opened the next time, so that no sheet blinks. Without the rulers the sheet is laid again at once.
- **Files and formats.** On a sheet that takes or gives a picture its rows for files and formats come out only when somebody asked for the values; the word in its head opens ComfyUI's own file picker.
- **ComfyUI's red** is hidden only where the line in `trouble.js` says the same. A file without a card of ours names the missing model and leads to ComfyUI's own list, which knows where it comes from. A trouble it does not know of keeps its frame and its notice.
- **Change a spot** opens `/underlight/?card=circle_it#<sheet>` after it has put this version on top.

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

For the table: `--ul-arrow`, `--ul-arrowlit`, `--ul-run`, `--ul-ground`, `--ul-shadow`. A picture always stands in its own colours, lit or not: only paper goes dark. A given picture with a hole (a circled place) shows the other given picture of the same size behind it, with a line around the hole. A new colour goes into both skins in `skins.js` and into `from_picture.js`; `test_look.py` says which is missing or cannot be read. `ruled(from, to, { width, shake, seed })` in `pencil.js` gives a pencil line as the `d` of a filled path. The head of a sheet is 52 px: 24 px of paper with the holes above ComfyUI's node, 28 px of title. The margin of the title is 24 px.

### What it leans on in ComfyUI, and what happens without it

| Name | Without it |
|---|---|
| `afterConfigureGraph` is waited for before the note of the file is taken | a dot in the tab, sheets jump once |
| `afterLoadGraph` when one comes back to a tab, `{ graph }` as argument of the hooks | the look of the last file stays until the next one is loaded |
| `workflow.activeWorkflow.changeTracker`: `captureCanvasState`, `reset`, `activeState` | a dot in the tab after a look inside or a run |
| `changeTracker.undoQueue`, `redoQueue`, `_restoringState` | a step back after another version arrived may change several values at once, and counts as what the person turned |
| `reconnected` of `api` | what was missed while the connection was gone shows when the page is seen again |
| `litegraph:set-graph` | `standing` is not called when one goes in or out |
| `[data-testid=transform-pane]`, `#graph-canvas` | sheets are seen settling |
| `api.queuePrompt`, replaced while a file of ours is in front | a run started here is known only from the desk, without `at` |
| `canvas.drawConnections`, `canvas.links_render_mode` | ComfyUI's own lines and dots |
| `asSerialisable()` of a graph, to know its hidden links | a click may find a line nobody sees |
| `canvas.linkConnector.isConnecting` | dots stay hidden while a line is pulled, except on the sheet pointed at |
| `[data-part=slot-dot]`, `[data-part=slot-label]` | dots and names are always seen |
| `[data-media-region]`, `.image-preview` | the picture comes up a little beside the place of the finished one, and ComfyUI's small one stands on the sheet that draws as well |
| `.lg-node[data-node-id]` | no roles, no lamp, no heads |
| `data-part` of `node-frame`, `node-body`, `node-header-row`, `node-title`, `node-collapse-button` | the look is not worn at all, or the title loses its lettering and its margin |
| `data-part=node-slots`, `slot-label`, `.image-preview` | the picture keeps ComfyUI's margin and the names of the dots |
| `node-state-outline-overlay`, `data-error` | the red frame and the selection leave out the upper edge of the paper |
| `--node`, `--node-foreground`, `--foreground`, `--muted-foreground`, `--secondary`, `--input` | ComfyUI's colours on our paper |
| `queue-button`, `queue-mode-menu-trigger`, `actionbar-panel`, `topbar-workflow-tabs` | louder bars |
| `--node-width`, `--node-height`, `[data-part=widget-row]`, `[data-media-region] .image-preview` | sheets higher than they need to be, a picture with empty edges |
| `graph.onConfigure`, `graph.onSerialize` | the places for this window get into the file |
| `[data-testid=graph-canvas-gutter]`, `[data-testid=zoom-controls-button]` | room is left for bars as they stand today |
| stores `missingModel` (`missingModelCandidates`, `refreshMissingModels`), `missingMedia`, `missingNodesError`, `executionError`, reached through `__vue_app__` | ComfyUI's red frames and notices stay on beside our line |
| `app.lastNodeErrors` | a job that ComfyUI refused has no line of ours, only ComfyUI's notice |
| `[data-subgraph-io-panel]`, `[data-part=socket-row]`, `[data-testid=subgraph-breadcrumb]`, `[data-breadcrumb-item]` | ComfyUI's panels, names and path stand beside ours inside a sheet |
| `[data-part=dropdown-upload] input` | the row for the file stays on a given picture instead of our word |
| `queue-notification-banner`, `queue-progress-overlay` | ComfyUI's notes come down below its bar while it draws |
| `subgraph-enter-button`, `app.canvas.openSubgraph` | ComfyUI's own way in stands beside ours |
| `data-widget-name`, `data-widget-type` | ComfyUI's text field and rows stand below ours |
| `extensionManager.focusMode` | ComfyUI's bars stay beside a chat |

## Sizes and places

The outermost sheets are laid for the window each time it changes, at 100 %, and at 80 % at the least. `plan.js` decides: a sheet that shows a picture has the shape of the picture plus what else stands on it, a sheet with words is as high as its contents, and the field one writes in gives way before the picture does. Beside a chat (1100 px wide or less) the picture lies above, what one turns whole below it, and what goes in at the foot. What one writes comes before places that may stay empty. Two columns only where the picture gains a quarter by it, for example a tall one.

- **What a sheet needs is asked of the page,** by making it as low as it can be for a moment (`measure`). So nothing has to be told here when a sheet gets other controls: `own` watches its elements, and `layAgain()` from `place.js` lays the sheets again with the next frame. A field that takes all the height left carries `data-ul-grows` (`own` with `grow` writes it). It needs at least what its parts cannot shrink below, and a `textarea` or `p` in it wants to show all its lines.
- **The file never learns of the window.** `onSerialize` writes the places back that were in the file, at every level, and also where the slots of the inner panels were, which ComfyUI measures anew at every visit. When the person drags, pulls or adds a sheet, what they see becomes the file's places, marked with `extra.underlight.places.wide`. What they arrange beside a chat is kept in `places.pane` and does not move the wide places. Undo takes both back.
- **The view stays theirs.** Somebody who has zoomed or moved the table keeps that until they open another sheet or the window changes between wide and narrow.
- **Inside a sheet** the parts keep the columns and widths of the file in a wide window, each as high as what is on it, and those below move up (`hang`). The one the picture leaves by takes the room that is free at its right (`widen`). Before that a title that would be cut gets its width, from the free room or from that picture (`loosen`). Beside a chat they lie one after the other in columns, each after all it gets something from (`inOrder`). Where even that does not fit at 80 %, the level is shown smaller. A picture that goes in lies on the first part it comes to and not on later ones, where it would look like what they made. What a person moves there is kept in `places.inside`. The deepest level, ComfyUI's own nodes, lies as the file has it.

### Inside

`data-ul-parts` on `<html>` marks a level whose nodes are sheets of ours. There ComfyUI's two panels and the names of the dots are away until somebody pulls a line, because the arrows and the values on the parts say the same. A value on a part is the control outside, found through every level (`sourceOf`), and turning it turns that one. A value that another part works out is shown and cannot be turned. The part the picture leaves by has the role `gives` and shows it, a part that takes a picture from outside shows that one, and a part with a sampler has paper for the picture that grows on it, but not beside a finished picture it knows no steps of. A clip that came out plays there without a sound.

### Arrows

They lie between sheets, outside and wherever an inner graph holds sheets or names its pairs in `extra.underlight.arrows`. Between ComfyUI's own nodes, and on a level where somebody bent a line by hand, ComfyUI's lines stay. Where another sheet lies in the way, an arrow leaves at the side and turns into the next sheet from above or below; where the gutter leaves no room for that, there is none, and inside there is none that would run behind a sheet. Its button that hides lines hides the arrows too. Another pack that draws over `drawConnections` after us wins: from the next change of level on, our arrows are gone and ComfyUI's lines and dots are back.

## The ruler

`python underlight/editor/ruler/ruler.py --tools <folder with puppeteer-core> --out <folder> --picture <a PNG> text_to_picture:anima film.json` tells how far a workflow is from the look we want. It opens cards of ours (`card:choice`, `card:choice:pace`) and files in the editor of a running ComfyUI (`--url`), goes into every level, and writes a picture of each, a JSON and a short table where a missed goal says `(no)`. Leave `--picture` out to see the workflow before its first run. A sheet that shows a clip stays empty either way. `--beside film.make-it-move=wanted.png` puts a level beside a picture of the aim. `--window 760x920` measures in a smaller window than 1680x960. The goals are one table at the top of `ruler/judge.py`; the names the ruler looks for in ComfyUI's page stand at the top of `ruler/reader.mjs` and may move with an update. "Picture, largest difference from its file" compares what the screen shows with the file at 96 places of every picture, so a veil or a tint over it is found. Paper that waits for a picture counts as a picture when its element carries `data-underlight-picture`. Lines are read from `link.path`, so whoever draws them must keep setting it.

## Rules

- The person's settings are never written. New nodes are switched on in the memory of this browser tab while a sheet of ours is open, and go back with it.
- Another tab of theirs looks as they left it. "Use these colours in all of ComfyUI" in ComfyUI's settings is their choice.
- Yellow means "you changed this": the slip, a circled place, and the number of a value, never its whole row. Nothing else is yellow.
- `python check.py cards editor` tests this folder.

## What bites

- The pages of ComfyUI 0.46 and 0.47 have no `data-part` names, so sheets stay plain there and work the same. When the look needs something new of the page, add it to `PARTS` in `plain.js`.
- A control with `own` on a sheet that shows a picture makes ComfyUI give the sheet 232 px more. `trim` in `place.js` takes them off again, on the outermost level only.
- ComfyUI makes a sheet that waits for its picture 106 px high while it loads. The places are therefore read from the file in `onConfigure`, not from the nodes.
- ComfyUI builds no element for a sheet far outside the view, and one without an element cannot be measured. `fit` comes first for that.
- `standing` waits for each `act`, so a slow one keeps the sheet hidden, at most seven seconds. A busy computer needs three of them by itself.
- What the light sets on a sheet (`--ul-by`, `--ul-dx` and so on) is registered as not inherited. An inherited one makes the browser work out every control of every sheet anew while somebody drags, ten times slower without a graphics card.
- ComfyUI takes the element of one file for the node of the same number in the next. Whoever marks a sheet takes the mark away again when `standing` says `left`.
- `z-index: -1` inside of a sheet lies between its paper and its shadow only for `::before` and `::after` of `.lg-node`; everything ComfyUI draws stands in a box of its own above both.
- ComfyUI shows a dot in the tab of every file that was never saved. On the tab of our sheet in front `settle.js` hides it until something is changed (`[data-testid=workflow-dirty-indicator]`).
- ComfyUI loads every `.js` here for everybody, also for those who never open a sheet. Keep the top of a file light, and fetch nothing from outside.
- ComfyUI's collection of templates, which it opens for a new user, stays away from a tab that was opened for a sheet: `Comfy.TutorialCompleted` is set in the page's memory (`underlight.js`), never in the person's settings. Without that name the collection opens once and is closed by hand.
- ComfyUI restores the tabs of last time after `setup`. A sheet opened before `workflow.tabsRestored` lands under them.
- ComfyUI rolls a new seed right after a run. Then the sheet no longer says what made its picture, so a sheet opens with that switched off. Run without a change rolls one beforehand.
- When the person switches back to the old nodes, a sheet still works and keeps its colours, wires and words. The peg holes, the lettering, the yellow marks and the glow need the new ones.
- `node_title_color` and the wire colours live in the canvas, not in CSS. `look.js` writes down what was there and puts it back.

This part alone opens New picture as a sheet in ComfyUI's editor and takes back what is drawn there.
Along come the page and the chat with New picture.
`python cli.py take editor --into <ComfyUI>`
