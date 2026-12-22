# cards: what the desk can do

A card does one thing. "Words to picture" is the first. The page, a chat and ComfyUI's editor all run the same graph for the same sheet, byte for byte; only the seed changes from try to try.

| File | What it does |
|---|---|
| `shelf.py` | reads the cards and their choices |
| `drawing.py` | `list_cards` and `make` |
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
| `quick` | a second, faster graph with its own `seconds` |
| `smallest_card` | gigabytes of graphics memory it was tried with |

4. Add `model.<id>` and a `part.<name>` for every node to the five files in `<card>/texts/`.
5. If the graph uses a new node, add its entry from `/object_info` to `captured/object_info.json`.

## What bites

- Anima ignores Chinese, Japanese and Korean and draws something else instead of failing. That is why `reads` exists. Letters to be drawn on a sign, in quotation marks, are allowed.
- With plain words Anima likes to undress people. `safe, ` in front helps, and turns "my cat" back into a cat.
- `seconds` were measured on an RTX 5080. Holding its memory down to 8 GB says that a model fits, not how fast a real 8 GB card is. That one is slower, and the desk says so.
