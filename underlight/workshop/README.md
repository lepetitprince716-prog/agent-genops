# workshop: a card of one's own

Turns a ComfyUI workflow somebody found into a card of the desk. The card lies in the person's folder, `user/underlight/cards/<id>/`, as plain JSON: `card.json` and `graphs/graph.json`, in the same form as ours in `cards/`. What only an own card has stands under `own`. No card holds code.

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
| `work.py`, `desk.py` | what was read is kept until a card is made of it; the operations |
| `files.py` | a second picture, a clip or a sound that a card takes |

## The job stays the same

Drawn with the values it came with, a card sends ComfyUI the job its workflow would have sent, field by field. `captured/heron.json` is a workflow with everything that makes this hard, `captured/heron.ran.json` is what ComfyUI's own editor sent for it. After an update of the editor, open the file there and compare again.

Two things are changed on purpose. Parts whose work nobody uses are left out, as ComfyUI leaves them out. A workflow that only shows its picture gets a part that saves it.

## What bites

- A sheet inside a sheet lists its inputs in its own order, and its values in the order of its inside. Go by the names.
- A pack may add settings to its nodes by a script. The file then holds more values than the node has settings, and only the open editor knows which is which. `job.read` names such parts in `doubtful`.
- Two seeds of one workflow may differ. As long as the seed is the one it came with, both stay; any other number goes to all of them.
- Names of cards are texts of the person. They go through `texts.bring`, never into `texts/`.
