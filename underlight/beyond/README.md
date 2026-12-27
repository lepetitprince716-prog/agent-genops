# beyond: the picture goes on past its edge

A person pulls an edge or a corner, blank paper appears, and the picture is drawn on into it. The old picture lies inside the new one with every byte it had, 16 bits and transparency too.

| File | Holds |
|---|---|
| `papers.py` | how much larger: sides in pixels or parts, or a shape people need |
| `rings.py` | how far the paper grows at a time, and what the model sees of it |
| `painting.py` | the nodes |
| `joining.py` | no step in colour where a ring begins, and the second pass keeps the light of the first |
| `grain.py` | film grain and rough paper, which a model smooths away, go on into the new part |
| `desk.py` | `lay_paper`, which shows the paper before anything is drawn, and the `paper` a card takes |
| `../cards/draw_beyond/` | the card |
| `../desk/page/beyond/` | the grips on the page, and the same shapes in JavaScript |

## The paper

`{"top": 0.5}` is half the picture above it, `{"right": 400}` pixels, `{"all": 0.3}` a step back on every side, `{"shape": "phone", "at": [0.5, 1]}` a shape with the picture at its foot. A number up to 8 is a part, a larger one pixels. All four sides in whole numbers are pixels, however few: so a paper is told, and so it is kept with a version, together with `of`, the version the paper lies under: the same paper with other words begins with that version again, new paper goes on from the one on top.

## Ring after ring

A model that sees little and has to draw much draws a scene of its own: a second head, a second horizon. So no ring is more new than `rings.WIDEST` of what the model sees, and the next one goes on from what is there by then. All rings of one paper are about alike.

A paper larger than the model likes is seen smaller, so that the whole picture is in view, and what was drawn small is gone over once more in tiles of full size. There the filler sees the first pass and is held to it. `rings.plan` is asked by the node and by the clock on the page, so the time that is told follows the paper.

## What bites

- The new paper is mirrored from the edge before it is drawn. The model hides it behind its mask, but colours at the border begin from it.
- Nothing of the mirror may stay: a fade over it would fold every line back on itself for a few pixels. So a ring begins at the very edge, and `joining.ring` takes out the shade by which the model differs from what the calm places of the old picture lead to.
- Every ring more is one more edge in a flat sky. A ring as wide as it may be is better than two.
- `Save, the rest untouched` reads the old file again and lays its own pixels on the larger sheet. It finds the file only when the picture comes straight from a loader.
- The picture that is shown meanwhile is the whole paper. `ui` facts are not used for it: the page knows the sides from the settings.

This part alone draws a picture on past its edges.
Along come the page and the chat with Text to image, and what it leans on: `circle`, `finish`, `keep`, `poster`.
`python cli.py take beyond --into <ComfyUI>`
