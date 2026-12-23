# circle: one place changes, the rest stays

A person marks a place and says what should be there. The place is cut out with some of its surroundings, a model draws it anew, and the result goes back into the picture inside the mark only. Every pixel outside keeps its bytes, also in 16-bit pictures and with transparency.

| File | Holds |
|---|---|
| `area.py` | the marked area, the view around it, the soft edge |
| `meeting.py` | takes the model's colour shift out, so that the edge does not show |
| `pixels.py` | reads and writes pictures with their own numbers |
| `cutting.py` | the nodes |
| `marks.py`, `desk.py` | marks from boxes, from a drawing and from ComfyUI's mask editor |
| `bringing.py` | a picture from outside on a new sheet |
| `../cards/circle_it/` | the card |
| `../desk/page/slip/` | the yellow slip on the page |

## A mark

A mark is one PNG in ComfyUI's input folder: the picture, see-through where it may change. `LoadImage` gives it as a mask and the mask editor opens it. It belongs to the version it was made on, so the same mark drawn again starts from the same picture.

`area.of(mark, width, height)` decides which pixels may change. The picture shown before drawing, the nodes and the tests all ask it.

## Using the pair in another card

```
LoadImage ─► Cut out the marked place ─► piece, place ─► any model ─► Put it back ─► Save, the rest untouched
LoadImage ─► mark ┘                  └─► cut ──────────────────────────┘ ─────────────┘
```

`piece` is an ordinary picture and `place` an ordinary mask, so an edit model works as well as a sampler. Give the card `"takes": {"mark": "mark"}` and bind `mark` and `picture` to the two loaders.

## The slip

```js
import { slip } from './slip/slip.js'
place.append(slip({ picture, words, say, done: ({ drawing, words, denoise }) => …, away: () => … }))
```

`drawing` goes to `mark_drawn`, which answers with the mark for `make`. `denoise` is null while the person leaves it alone, so that an AI that writes the words may still choose it. `slip/try.html?sheet=<id>` shows it alone.

## What bites

- ComfyUI's own `SaveImage` cuts to 8 bits, and its loader is off by a little for JPEG and 16-bit pictures. `Save, the rest untouched` therefore reads the file again and writes only the changed pixels. It finds the file only when the picture comes straight from a loader.
- The model draws a scene of its own when the mark fills the whole view. `around` 2 leaves it something to continue, and up to 3 where that costs no sharpness.
- Colours that leave the model differ a little from those that went in. `meeting.settled` measures that outside the mark and leaves out places that really changed. It also measures the rim just inside, where a model likes to begin a shade of its own; without that a removed thing leaves a faint box on a plain wall.
- `Redraw the place` turns the denoise and, with it, how closely the filler looks at the old picture inside the mark. A lower denoise alone gives double lines and another person. A new thing comes only at 1, where the place is hidden from the filler. Even 0.65 does not promise the same person; a small mark does.
- At 1 the filler sees the outer four pixels of the mark. With none it draws past the mark and a ball is cut off flat; with eight or twelve red hair stays red when it should turn black.
- A mark in the exact shape of the thing does not help this model: a sweater cut out to the pixel still came back in two colours. So there is no model here that finds shapes.
