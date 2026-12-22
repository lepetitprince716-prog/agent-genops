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
