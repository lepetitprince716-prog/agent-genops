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
 "steps": {"draw": "step.draw"}
}
```

| Key | Meaning |
|---|---|
| `parts` | the nodes on this card. A node no card names goes to the card that needs it first |
| `title` | key of the card's title |
| `at`, `size` | place and size. Left out, the cards stand in columns from left to right |
| `show` | the controls on the outside, in this order. A control goes where `bind` says, or where its own `"to": ["part.input"]` says. One control may drive several inputs |
| `names` | labels for wires and fields, by the name of the slot or by its type |
| `picture` | this card shows the result and is made large |
| `fold` | make a card of one node a closed card too, so that only its `show` is visible |
| `steps` | titles for the parts inside, by part |

Every `label`, `title` and `names` value is a key for `say`. A graph without `cards` gets the usual ones: what goes in, the work, what comes out.

## Inside a card

Parts stand in columns from left to right, each as close as it can to the one that needs it. A wire to the next column is drawn. A longer one would run across other parts, so it is written as a name at both of its ends, in the words of `names`, `show` or the title of the part it comes from. Give the parts good `steps`.

## A sheet from another computer

`canvas.rebuild(document, definitions, say)` lays a saved sheet again for the ComfyUI and the language that open it. The editor asks for it by itself, through the operation `lay_again`.

- Values, places, sizes, colours, names and notes of the person stay. A model file is found again when this computer keeps it in another folder.
- It returns None and the sheet stays as it was saved when somebody changed the wires, added a bend to one, or put another setting on the outside of a card.
- `extra.underlight` in the document carries the recipe, its words, and `parts`: the name of every part by the id it runs under, such as `2:2011`.

## Checking

`python underlight/check.py canvas` runs the tests of this part and of the compiler.

`python underlight/canvas/compare.py --tools <folder with puppeteer-core> --out <folder> --look <graph.json> ...` opens each sheet in the editor of a running ComfyUI and holds what the editor would run against the graph, field for field. Only this proves that a sheet is right: run it after every change here and after an update of ComfyUI's editor. `--look` adds pictures of the sheet and of the inside of its cards, `--plain` leaves our look away, `--definitions` takes a saved `/object_info`, so that nodes that are not installed can be checked too.

## What bites

- A control is an input of the card whose wire ends on the setting inside. The editor reads the card's `widgets_values` by position over all inputs that end on a setting, also the ones another card feeds, so each of them needs a value there.
- Words set on the outside of a card reach the model exactly as they are written. Inside, and on a plain node, the editor treats `{a|b}` and `//` as commands. The compiler writes such words so that they come out unchanged.
- Names are kept in `properties.underlight`. A card and a part may have the same name; a card is a node whose type is one of the file's subgraphs.
- The view of a 3D preview is not in the file. The editor starts it at its own default.

The compiler itself is in `cwc/`, with its own `README.md`.
