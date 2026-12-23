# cards: what the desk can do

A card does one thing. "Words to picture" is the first. The page, a chat and ComfyUI's editor all run the same graph for the same sheet, byte for byte; only the seed changes from try to try.

| File | What it does |
|---|---|
| `shelf.py` | reads the cards and their choices |
| `drawing.py` | `list_cards` and `make` |
| `dials.py` | what a real parameter may be turned to |
| `holding.py` | what a new version takes over from the one before, and what the person holds |
| `trying.py`, `turning.py` | several values side by side, going on with one, giving a setting back |
| `laying.py`, `on_the_canvas.py` | the graph as ComfyUI runs it and as its editor shows it |
| `from_editor.py` | a run from the editor becomes the next version of its sheet |
| `takes.py`, `wearing.py` | what a card works on besides words, and what a picture wears |
| `timing.py` | how long it takes on this graphics card |
| `small_nodes.py` | the nodes ComfyUI lacks |
| `pretend.py` | a made-up ComfyUI for tests |
| `writing/<id>.md` | how to write for one model. An AI gets it from `list_cards(card=...)`, or from `make` without a `prompt` |

## Add a model to a card

1. Put the graph into `<card>/graphs/`, with a `_sheet` as in `canvas/README.md`. Write out every setting of every node, defaults too: the editor sends them all, and a test compares.
2. Add the bundle to `models/models.json` and a writing card of 15 to 30 lines: method and facts, no taste.
3. Add a choice to `card.json`:

| Key | Meaning |
|---|---|
| `graph`, `model`, `writing` | the three from above |
| `seconds` | measured time by the name of the graphics card. No other card is ever told this number |
| `reads` | the languages it reads. Left out: any. Words it cannot read are not sent to it |
| `lead` | put before plain words of a person. The words of an AI go as they are |
| `dials` | the real parameters of this graph, see below |
| `pixels` | the least and the most width times height it draws well |
| `smallest_card` | gigabytes of graphics memory it was tried with |

4. Add `model.<id>` and a `part.<name>` for every node to the five files in `<card>/texts/`.
5. If the graph uses a new node, add its entry from `/object_info` to `captured/object_info.json`.

## Dials

A dial is one real parameter of one graph: `width`, `height`, `steps`, `cfg`, `sampler`, `scheduler`, `denoise`, under the names every ComfyUI user knows. `seed` is there where the card lists it, and `strength` belongs to a style.

```json
"dials": [
  {"id": "steps", "low": 4, "high": 16, "step": 1},
  {"id": "sampler", "tried": ["euler", "er_sde"]}
]
```

- In this order the page and the editor show them, so put first what changes the picture most.
- The tested value is the one that stands in the graph. It is written nowhere else. Where a value goes says `_sheet.bind`.
- `tried` are the values somebody has looked at. Any other word ComfyUI knows for this input works too.
- What a graph does not follow has no dial. A model made for CFG 1 has no `cfg`; a sampler with its own fixed steps gets a node that turns one number into them, as `moss/steps.py` does.
- A size is brought to the nearest this model draws well, and the answer says so (`brought_to`).

A control whose `options` hold values, such as `shape` or `pace`, is only a name for them: `"wide": {"width": 1216, "height": 832}`. `only_for` names the models that have it. What is kept with a version are always the values.

Who turns a dial: the AI for each picture, until the person does. From then on the person holds it (`touched`), and an AI that sends another value gets the trouble `person_holds` instead of a picture, unless it names the setting in `asked_for`. `give_back` lets go of it.

A new version keeps the values of the one before it as long as the model is the same. With another model the size goes along, and what the person holds if that model has it. The seed stays while anything else changes; when nothing does, it is another try with a new one.

`try_values` draws up to five values of one setting as one job and one version. What is the same in all of them is in the graph once. Each piece of the version carries its value in `facts`, and arrives when it is ready.

## What bites

- Anima ignores Chinese, Japanese and Korean and draws something else instead of failing. That is why `reads` exists. Letters to be drawn on a sign, in quotation marks, are allowed.
- With plain words Anima likes to undress people. `safe, ` in front helps, and turns "my cat" back into a cat.
- `seconds` were measured on an RTX 5080. Holding its memory down to 8 GB says that a model fits, not how fast a real 8 GB card is. That one is slower, and the desk says so.
