# change: the whole picture, by saying so

The card `cards/change_by_words/` gives a picture and an instruction to a model that draws the whole picture anew: another place, season, hour, medium. What comes back is laid over the old picture here.

| File | Holds |
|---|---|
| `taking_over.py` | how much of the new picture counts, and the sentence about what moved |
| `nodes.py` | `Take over what may change`, and the two that let a second picture be there or not |
| `desk.py` | `what_moved`, and what may be given as a second picture |
| `../keep/moved.py` | the comparison both rest on |
| `../desk/page/moved/` | the line one pulls between before and after, anywhere on the picture, and the three choices below it, which act on the finished picture |

## What may change

| Setting | What counts |
|---|---|
| `little` | places that became something else. Everything that stayed the same keeps its old numbers, byte for byte. When nearly everything changed, everything counts |
| `light` | only light and colour, carried over softly. Every line stays the old one |
| `all` | the picture as the model drew it |

It is the last step of the graph and has nothing to do with the drawing. Turned with the same seed, ComfyUI still has the drawing and only this step runs.

## The way through

```
LoadImage ─► Cut out the marked place, all of it ─► piece ─► any model ─► Take over what may change ─► Save, the rest untouched
                                                  └─► cut ─────────────────────┘ ───────────────────────────┘
```

The pair from `circle` brings the picture to the size the model likes and keeps 16 bits, transparency and colour profile. So the size that comes out is the size that went in, whatever the model draws.

## What it says

The sentence comes from `keep.moved` and never from a model that looks at pictures. Where `finish` has the files that find faces, it begins with the faces of the old picture: stayed, kept its lines in another light, changed in part, drawn anew. `what_moved` answers the same for any place an AI names.

## A second picture

`example` in the settings is a sheet, one of its versions, or a file: "in the colours of this one", "she wears the scarf from that one". The words call it image 2. The graph is the same with and without it, so one sheet shows both.

## Another model

A graph with this beginning and end, a choice in `card.json`, a writing card. If it gives back a picture that is moved by more than two hundredths, it is taken as it is, and nothing of the old one can be kept.

## What bites

- A model shifts the picture by a pixel or two and gives it a shade of its own. Compare only after `align`, or every edge counts as changed.
- Light carried over from a picture that is another scene is nonsense. It holds for another hour or weather over the same drawing.
- A new wish begins with the picture on top; the same wish again, with other settings or another seed, with the picture it began with.

This part alone changes a whole picture by a sentence.
Along come the page and the chat with Text to image, and what it leans on: `circle`, `finish`, `keep`, `poster`.
`python cli.py take change --into <ComfyUI>`
