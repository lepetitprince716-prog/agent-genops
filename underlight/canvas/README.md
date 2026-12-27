# canvas: a graph becomes a sheet

`canvas.sheet(graph, definitions, say, shown=None)` returns the document that ComfyUI's `app.loadGraphData` takes.

| Argument | What it is |
|---|---|
| `graph` | the flat graph with its values already in place, and its `_sheet` recipe |
| `definitions` | what ComfyUI answers at `/object_info` |
| `say(key)` | a label of the recipe in the person's language |
| `shown` | a finished picture for the result card: `{"filename", "subfolder", "type"}` |

The sheet runs the same graph, value for value. It only looks different.

## The recipe

```json
"_sheet": {
 "format": 1,
 "bind": {"prompt": ["pos.text"], "seed": ["draw.seed"]},
 "cards": {
  "draw":   {"parts": ["pos", "draw", "open"], "title": "draw", "at": [0, 60], "size": [400, 560], "names": {"IMAGE": "picture"},
             "show": [{"control": "prompt", "label": "words"}, {"control": "seed", "label": "seed"}]},
  "result": {"parts": ["save"], "title": "result", "at": [510, 0], "size": [860, 700], "names": {"images": "picture"}, "picture": true}
 },
 "steps": {"draw": "part.draw"}
}
```

| Key | Meaning |
|---|---|
| `parts` | the nodes on this card. A node no card names goes to a card that needs it, so name shared ones |
| `title` | key of the card's title |
| `at`, `size` | place and size. Left out, the cards stand in columns from left to right |
| `show` | the controls on the outside, in this order. A control goes where `bind` says, or where its own `"to": ["part.input"]` says. One control may drive several inputs |
| `names` | labels for wires and fields, by the slot's name or type, on a closed card also by `part.slot` |
| `picture` | this card shows the result and is made large |
| `inside` | cards of the same form inside this one, in order. Each level can have its own |
| `fold` | make a card of one node a closed card too, so that only its `show` is visible |
| `steps` | titles for the parts inside, by part |
| `weighs` | seconds or so that the long parts take, by part. While it is being made, the page names the part at work and sees a long end coming |

Every `label`, `title` and `names` value is a key for `say`. A graph without `cards` gets the usual ones: what goes in, the work, what comes out.

## Cards inside a card

```json
"move": {"title": "card.move", "show": [{"control": "seed", "to": ["draw_first.noise_seed", "draw_second.noise_seed"], "label": "seed"}], "inside": {
 "steps": {"parts": ["steps", "cfg", "which_steps"], "title": "card.steps", "at": [281, 392], "size": [744, 316],
           "names": {"which_steps.output": "steps"}, "show": [{"control": "steps", "to": ["steps.value"], "label": "steps"}]},
 "draw": {"parts": ["draw_first", "draw_second"], "title": "card.draw", "at": [281, 0], "size": [344, 284]}
}}
```

- The outer card needs no `parts` of its own. A part no inner card names goes to one that needs it.
- `show` of any card may point to a part at any depth below. The setting is a field on every card on the way, fed from the outermost one.
- Numbers that several cards use are parts of one inner card with `show`. Its outputs go to the others.
- A field that is fed shows the number that will arrive. Constants and switches are followed (`arriving.py`); where something has to run first, the field shows the node's default.
- Pictures, words, film, sound and 3D shapes are drawn. Everything else, and whatever would cross a sheet or another wire, is a name at both ends, so name the outputs in `names`.
- `extra.underlight.arrows` of the inner graph lists every pair of neighbours that something goes between, as `[from, to, kind]` with the kind `picture`, `words` or `numbers`, also where ComfyUI's own line is not drawn. Draw arrows from this list.
- `at` and `size` count as everywhere in ComfyUI, from below the title. Our look shows 52 px above that place: leave 24 px between sheets that belong together and 56 where an arrow lies.
- An inner card with a sampler shows the picture it is working on. The outermost one does not, its picture has a sheet of its own.

The deepest level is laid out for a window of 1590 x 760 at full size: high columns are split, wide rows stand in two bands. ComfyUI's own nodes keep ComfyUI's name in the reader's language there; `steps` still names their wires.

## Inside a card

Parts stand in columns from left to right, each as close as it can to the one that needs it. A wire to the next column is drawn. A longer one would run across other parts, so it is written as a name at both of its ends, in the words of `names`, `show` or the title of the part it comes from. Give the parts good `steps`.

## A sheet from another computer

`canvas.rebuild(document, definitions, say)` lays a saved sheet again for the ComfyUI and the language that open it. The editor asks for it by itself, through the operation `lay_again`.

- Values, places, sizes, colours, names and notes of the person stay. A model file is found again when this computer keeps it in another folder.
- It returns None and the sheet stays as it was saved when somebody changed the wires, added a bend to one, or put another setting on the outside of a card.
- `extra.underlight` in the document carries the recipe, its words, and `parts`: the name of every part by the id it runs under, such as `2:2011`, or `2:2105:2011` two levels deep.

## Checking

In the folder of the pack, or a piece with `--tests`, `python check.py canvas` tests this part and the compiler.

`python canvas/compare.py --tools <folder with puppeteer-core> --out <folder> <graph.json> ...` opens each sheet in the editor of a running ComfyUI (`--url`) and holds what it would run against the graph, field for field. Only this proves a sheet right: run it after every change and every update of ComfyUI's editor. `npm install puppeteer-core` makes the folder. `--turn` turns one number or switch on each sheet and node that has one and checks that it arrives where it should and nowhere else, also after saving and opening. `--look` adds pictures of the sheet and the inside of its cards, `--plain` leaves our look away, `--chrome` is needed outside Windows, `--definitions` takes a saved `/object_info`, for nodes not installed.

## What bites

- Numbers of nodes are used once in the whole file, over all levels. The editor loses pictures of inner cards otherwise.
- The compiler in `cwc/` reads one level of cards. `reading.py` reads any depth and is held against what the editor exported (`captured/clip.edited.json`).
- A control is an input of the card whose wire ends on the setting inside. The editor reads the card's `widgets_values` by position over all inputs that end on a setting, also the ones another card feeds, so each of them needs a value there.
- Words set on the outside of a card reach the model exactly as they are written. Inside, and on a plain node, the editor treats `{a|b}` and `//` as commands. The compiler writes such words so that they come out unchanged.
- Names are kept in `properties.underlight`. A card and a part may have the same name; a card is a node whose type is one of the file's subgraphs.
- The view of a 3D preview is not in the file. The editor starts it at its own default.

The compiler itself is in `cwc/`, with its own `README.md`.

This part alone lays a graph as a sheet for ComfyUI's editor, which is how Text to image gets there.
Along come the page and the chat with Text to image.
`python cli.py take canvas --into <ComfyUI>`
