# circle: one place changes, the rest stays

A person marks a place and says what should be there. The place is cut out with some of its surroundings, a model draws it anew, and the result goes back into the picture. Every pixel that was not meant keeps its bytes, also in 16-bit pictures and with transparency.

Two models can do it. Anima Inpainting fills the marked place from words that describe it, and changes nothing outside the mark. MOSS-Image Edit follows an instruction ("Change her blue shirt to white. Everything else stays unchanged."), and there the mark only says what is meant: the shirt turns white to its last button, although only a part of it was circled.

What stays and only looks different goes to MOSS, and what goes, comes or becomes another thing goes to Anima, because Anima draws a thing anew and MOSS holds on to what is there. Fifty-one wishes drawn once with each, counted at full size; right means that the wish is done and nothing else is harmed:

| Wishes | Anima | MOSS |
|---|---|---|
| 13 colours and clothes | 1 | 8 |
| 13 faces | 2 | 10 |
| 4 views through a window | 0 | 2 |
| 6 things to take away | 4 | 1 |
| 12 things to add or replace | 9 | 4 |
| 3 hands | 1 | 0 |
| 51 with one model for all | 17 | 25 |
| 51 with the model of the kind | 34 | |

The rule was read from thirty-nine of them. On the other twelve it gave 8, MOSS alone 6 and Anima alone 5.

| File | Holds |
|---|---|
| `area.py` | the marked area, the view around it, the soft edge |
| `reach.py` | how far a change went, and which part of it was meant |
| `meeting.py` | takes the model's colour shift out, so that the edge does not show |
| `pixels.py` | reads and writes pictures with their own numbers |
| `cutting.py` | the nodes |
| `marks.py`, `desk.py` | marks from boxes, from a drawing and from ComfyUI's mask editor |
| `bringing.py` | a picture from outside on a new sheet |
| `../cards/circle_it/` | the card |
| `../desk/page/slip/` | the yellow slip on the page |

## A mark

A mark is one PNG in ComfyUI's input folder: the picture, see-through where it may change. `LoadImage` gives it as a mask and the mask editor opens it. What was marked out inside it is a trace less solid than the rest, and stays as it is whatever a model does there. A mark belongs to the version it was made on, so the same mark drawn again starts from the same picture.

`area.of(mark, width, height)` decides which pixels may change. The picture shown before drawing, the nodes and the tests all ask it.

## Using the pair in another card

```
LoadImage ─► Cut out the marked place ─► piece, place ─► any model ─► Put it back ─► Save, the rest untouched
LoadImage ─► mark ┘                  └─► cut ──────────────────────────┘ ─────────────┘
```

`piece` is an ordinary picture and `place` an ordinary mask, so any model can stand there. `Put back what changed` is the way back for an edit model. It finds what really changed, takes the parts that touch the mark and are of a kind with what changed inside it, and goes no farther than twice the length of the mark. Where the thing reaches beyond that or beyond the view, the change fades out and the answer says so. When the model drew everything anew, the mark alone counts. Give the card `"takes": {"mark": "mark"}` and bind `mark` and `picture` to the two loaders.

To draw on beyond the edge of the picture:

- The rim is inside the mark twice over. At denoise 1 the filler sees its outer four pixels, and `Put it back` fades the new part in over twelve. On grown paper both hold whatever the paper was filled with, so fill it with colours that go on from the edge, never with white.
- `Save, the rest untouched` writes into the file's own numbers only when the new picture has the size of the file. A larger one is written with 8 bits, no transparency and no colour profile. Join it with `pixels.read` and `pixels.write` instead.
- `area.view` never shows more than there is. A mark along one edge has old picture on one side only, so set the view yourself and keep a strip no wider than the old picture seen beside it. With less to continue the filler draws a scene of its own.

To take a thing away and keep what lies behind it:

- Use Anima with the words in `gone` of `card.json` at denoise 1. Of six things it left no trace of four. Of the other two a part lay outside the mark: the newspaper was completed into a folded cloth, and the handle of the umbrella stayed. Mark the shadow and the reflection with the thing.
- Do not use MOSS for it. Five of six stayed, took a neighbour along, or left a rectangle of another shade.

## The slip

```js
import { slip } from './slip/slip.js'
place.append(slip({ picture, words, say, ways, done: ({ drawing, words, model, denoise }) => …, away: () => … }))
```

`drawing` goes to `mark_drawn`, which answers with the mark for `make`. `gone` is true when the person pressed the button that only takes away: then the words come from `gone` of the model in `card.json`, because a filler has to hear what lies behind a thing and not its name. `ways` is what `ways_to_change` answers. `model` and `denoise` are null while the person leaves them alone, so that an AI that writes the words may still choose them. `slip/try.html?sheet=<id>` shows it alone.

## What bites

- ComfyUI's own `SaveImage` cuts to 8 bits, and its loader is off by a little for JPEG and 16-bit pictures. `Save, the rest untouched` therefore reads the file again and writes only the changed pixels. It finds the file only when the picture comes straight from a loader.
- The model draws a scene of its own when the mark fills the whole view. `around` 2 leaves it something to continue, and up to 3 where that costs no sharpness.
- Colours that leave the model differ a little from those that went in. `meeting.settled` measures that outside the mark and leaves out places that really changed. It also measures the rim just inside, where a model likes to begin a shade of its own; without that a removed thing leaves a faint box on a plain wall.
- `Redraw the place` turns the denoise and, with it, how closely the filler looks at the old picture inside the mark. A lower denoise alone gives double lines and another person. A new thing comes only at 1, where the place is hidden from the filler. Even 0.65 does not promise the same person; a small mark does.
- At 1 the filler sees the outer four pixels of the mark. With none it draws past the mark and a ball is cut off flat; with eight or twelve red hair stays red when it should turn black.
- A mark in the exact shape of the thing does not help the filler: a sweater cut out to the pixel still came back in two colours. So there is no model here that finds shapes.
- Colours alone do not tell whether a mark cuts through a thing. Of thirteen whole marks three were called cut, and of fifty-two cut ones a third were missed, so nothing warns by itself. The button that takes away says that all of it has to be circled.
- An edit model likes to change the neighbour too: the trousers with the jumper. `reach` tells them apart by what a colour was and what it became. It cannot tell apart two things of one colour that touch each other and both changed; the words have to say what stays.
- `Put back what changed` tells how far it went as `ui={"underlight_facts": [...]}`. The hub keeps such facts with the picture, and `look` says them.
