# editor: our sheets inside ComfyUI

`/?underlight=<sheet>` opens the version on top, with its picture. Run puts the new picture on the same sheet, and the page and the chat see it at once.

| File | What it does |
|---|---|
| `underlight.js` | the way in: settings, tabs, Run |
| `sheet.js` | opens a sheet, adds kind and pace to its card, marks changes, follows the sheet |
| `look.js`, `look.css`, `palette.js`, `skins.js` | the look: dark room, lit table |
| `plain.js`, `plain.css` | whether this page of ComfyUI can carry the look. If not, a sheet appears in ComfyUI's own |
| `from_picture.js`, `oklab.js` | a skin from the picture on the sheet |
| `slip.js`, `yellow.js` | a note with ways out, and yellow for what the person changed |
| `lay_again.js`, `drawers.js` | belong to `canvas` and `drawers` |
| `ruler/` | measures an open workflow against the look we want |

## The ruler

`python underlight/editor/ruler/ruler.py --tools <folder with puppeteer-core> --out <folder> --picture <a PNG> text_to_picture:anima film.json` tells how far a workflow is from the look we want. It opens cards of ours (`card:choice`, `card:choice:pace`) and files in the editor of a running ComfyUI (`--url`), goes into every level, and writes a picture of each, a JSON and a short table where a missed goal says `(no)`. Leave `--picture` out to see the workflow before its first run. A sheet that shows a clip stays empty either way. `--beside film.make-it-move=wanted.png` puts a level beside a picture of the aim. `--window 760x920` measures in a smaller window than 1680x960. The goals are one table at the top of `ruler/judge.py`; the names the ruler looks for in ComfyUI's page stand at the top of `ruler/reader.mjs` and may move with an update. Paper that waits for a picture counts as a picture when its element carries `data-underlight-picture`. Lines are read from `link.path`, so whoever draws them must keep setting it.

## Rules

- The person's settings are never written. New nodes are switched on in the memory of this browser tab while a sheet of ours is open, and go back with it.
- Another tab of theirs looks as they left it. "Dress all of ComfyUI like the desk" in ComfyUI's settings is their choice.
- Yellow means "you changed this". Nothing else is yellow but Run.
- `python check.py cards editor` tests this folder.

## What bites

- The page of ComfyUI 0.46 has no `data-part` names, so sheets stay plain there and work the same. When the look needs something new of the page, add it to `PARTS` in `plain.js`.
- ComfyUI loads every `.js` here for everybody, also for those who never open a sheet. Keep the top of a file light, and fetch nothing from outside.
- ComfyUI restores the tabs of last time after `setup`. A sheet opened before `workflow.tabsRestored` lands under them.
- ComfyUI rolls a new seed right after a run. Then the sheet no longer says what made its picture, so a sheet opens with that switched off. Run without a change rolls one beforehand.
- When the person switches back to the old nodes, a sheet still works and keeps its colours, wires and words. The peg holes, the lettering, the yellow marks and the glow need the new ones.
- `node_title_color` and the wire colours live in the canvas, not in CSS. `look.js` writes down what was there and puts it back.
