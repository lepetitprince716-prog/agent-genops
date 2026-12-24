# workshop: a card of one's own

Makes cards of the desk in two ways: of the steps somebody just did on a sheet, and of a ComfyUI workflow they found. A card can be changed by talking about it, every change can be taken back, and it can be given to somebody else as one file. The card lies in the person's folder, `user/underlight/cards/<id>/`, as plain JSON: `card.json` and `graphs/graph.json`, in the same form as ours in `cards/`. What only an own card has stands under `own`. No card holds code.

| File | What it does |
|---|---|
| `carried.py` | finds the workflow in a file: `.json` of the editor or of the interface, a picture, a clip, a sound |
| `job.py` | what ComfyUI would run for it: sheets inside sheets, reroutes, primitives, named wires, muted and bypassed parts |
| `wiring.py` | what the parts are for: where words and pictures go in, what draws, what comes out |
| `knobs.py` | every setting under the name the world has for it, the most telling first |
| `needs.py` | model files and node packs, and which of them are here |
| `gist.py` | all of this in at most 1500 tokens for an AI, and as facts for a page |
| `stages.py` | the few sheets one sees after opening the card in the editor |
| `making.py` | the card |
| `own_card.py` | the shelf with the person's cards, and what such a card does in its own way |
| `work.py`, `desk.py` | the last 30 workflows read are kept; the operations |
| `files.py` | a second picture, a clip or a sound that a card takes |
| `grouped.py` | unfolds group nodes, which ComfyUI had before sheets inside sheets |
| `steps.py`, `running.py` | a card of several steps: what belongs to it, and doing one after the other, also after a restart |
| `changing.py` | settings out and in, a value for good, another model, a style, a further step; every change on a pile |
| `giving.py`, `clean.py` | the file for somebody else, what must not go along, and what may not come in |
| `faces.py` | the two pictures a card shows on its envelope: those it was made of, else the first one it draws |

On the page `desk/page/workshop/` has three sheets: `reading.js` for a workflow somebody brings, `keeping.js` for steps, `changing.js` for a card that is there. What they share is in `parts.js`. In ComfyUI's editor `editor/make_card.js` hands over what is open there, with the job the editor would send.

## A card of steps

`own.steps` holds what each version was drawn with: card, model, settings, and words if the person said something new at that step. Outside, the card is the one that does its first step, with the settings kept from then. The next step begins when `jobs.after` tells that a version is finished, so a step that failed goes on after `draw_again`. What belongs to one picture only is not kept: a marked place (`running.BY_HAND`) is asked for again, and numbers of colour areas are dropped. A card of a workflow gets further steps under `own.then`.

## Changing and putting away

What is chosen on the page arrives as one `change_card`, so that `undo_change` takes it back as one. A card that is put away lies in `user/underlight/cards put away/`, and `take_card_out` brings it back. No two own cards have the same name: the second gets a number.

## A file for somebody else

A card of a workflow is given away as a workflow that opens in any ComfyUI, with the card in `extra.underlight_card`. `clean.py` takes out folders, names, keys and addresses; prompts of the first step, words the workflow came with, and names of pictures are left out before. The workflow holds a harmless sentence in their place, because an empty one draws whatever the model likes. Words of later steps go along, and the answer says so. A file that comes in is checked against the keys a card may have, and the person is asked before it is taken in.

## Files, titles and what is missing

What a card takes beside the picture on the table (`files.py`) is chosen on the card itself and goes along as the name it has in ComfyUI's input folder. The title of a step that sets letters is a field on the card, `steps._with_title` keeps the small lines around it. `needs.told` names each missing file with its folder and every way to it, and the page asks for it with `look_at_card` when a card is taken in the hand.

## The job stays the same

Drawn with the values it came with, a card sends ComfyUI the job its workflow would have sent, field by field. `captured/heron.json` is a workflow with everything that makes this hard, `captured/heron.ran.json` is what ComfyUI's own editor sent for it. After an update of the editor, open the file there and compare again.

Two things are changed on purpose. Parts whose work nobody uses are left out, as ComfyUI leaves them out. A workflow that only shows its picture is made to save it.

## What bites

- A sheet inside a sheet lists its inputs in its own order, and its values in the order of its inside. Go by the names.
- A pack may add settings to its nodes by a script. The file then holds more values than the node has settings, and only the open editor knows which is which. `job.read` names such parts in `doubtful`.
- Two seeds of one workflow may differ. A new number goes to those its author let roll, or to that of the first drawing; the others stay.
- Names of cards are texts of the person. They go through `texts.bring`, never into `texts/`.

This part alone makes cards of steps and of workflows somebody found.
Along come the page and the chat with Text to image, and what it leans on: `packs`.
`python cli.py take workshop --into <ComfyUI>`
