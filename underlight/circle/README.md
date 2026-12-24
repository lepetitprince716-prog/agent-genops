# circle: one place changes, the rest stays

A person marks a place and says what should be there. The place is cut out with some of its surroundings, a model draws it anew, and the result goes back into the picture. Every pixel that was not meant keeps its bytes, also in 16-bit pictures and with transparency.

Two models can do it. FLUX.2 klein follows an instruction ("Change the colour of her blue shirt to white. Keep everything else unchanged."), and there the mark only says what is meant: the shirt turns white to its last button, although only a part of it was circled. Anima Inpainting fills the marked place from words that describe it, and changes nothing outside the mark.

klein is the default, because it did more than twice as many wishes right as Anima, reads any language and needs the same download as the card that changes the whole picture. Anima stays for another thing in the place of the one there. MOSS-Image Edit was a third choice and is gone: it was better only at windows, where neither is good enough. Fifty-one wishes drawn once with each, counted at full size with the names of the models hidden; right means that the wish is done and nothing else is harmed:

| Wishes | klein | MOSS | Anima |
|---|---|---|---|
| 13 colours and clothes | 12 | 6 | 1 |
| 13 faces | 12 | 10 | 3 |
| 4 views through a window | 0 | 2 | 0 |
| 6 things to take away | 6 | 1 | 3 |
| 12 things to add or replace | 6 | 4 | 7 |
| 3 hands | 0 | 0 | 1 |
| all 51 | 36 | 23 | 15 |
| 12 of them nothing was tuned on | 9 | 5 | 3 |

In a person's own bare words, without an AI, the twelve came out right with klein 11 times in English and 9 times in Chinese, with MOSS once and twice, with Anima 4 times in English. One seed each.

At a second seed klein did 41 of the 51, this time counted with the name of the model known and with longer words that listed what to keep. "Keep her pale skin, her freckles" covered a face with red spots. It gave five roses for three, a cup with two handles, put a new thing beside the marked empty place, and left hands nearly as they were.

Skin inside the mark comes back lighter: measured on eight wishes with three people by 0 to 7 steps of L* with klein, by 0 to 14 with MOSS, by -3 to 7 with Anima. `Keep the colour of the skin` (`../finish/skin.py`) puts it back as the last step: of 326 faces and hands on earlier pictures, 125 had moved by more than 1.5 steps of L* in the median and 19 did afterwards. Of those, most are a few pixels at the edge of a mark, faces half in shadow where the middle jumps from one side to the other, or a hand in another pose.

Through a window the hour changes the light of the whole room, and klein paints it so. Only the marked part of that is taken over, and a cat is half in the night. That wish belongs to the card that changes the whole picture.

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

A mark is one PNG in ComfyUI's input folder: the picture, see-through where it may change. `LoadImage` gives it as a mask and the mask editor opens it. What was marked out inside it is a trace less solid than the rest, and stays as it is whatever a model does there. A mark belongs to the version it was made on, so the same mark drawn again starts from the same picture. An AI that made one and does not hand it on gets the last one of the version on top.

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

- Use klein with "Remove the red bicycle. Keep everything else unchanged." Six of six were gone without a trace, the handle of the umbrella that lay outside the mark as well. The words in `gone` of `card.json` name no thing, because nobody has said what it is; with klein those took away six of six as well.
- Anima with its words in `gone` at denoise 1 is the second way. It left no trace of three of six; what lies outside the mark stays or is completed into something new. Mark the shadow and the reflection with the thing.
- Do not use MOSS for it. Five of six stayed, took a neighbour along, or left a rectangle of another shade.

## The slip

```js
import { slip } from './slip/slip.js'
const laid = slip({ picture, words, say, ways, done: ({ drawing, words, model, denoise }) => …, away: () => … })
place.append(laid, laid.words)
```

`laid` is the picture with its pencil, `laid.words` what is written and chosen, for the sheet beside it. The colours are those of `room.css`, the hand of `tool/`. `drawing` goes to `mark_drawn`, which answers with the mark for `make`. `gone` is true when the person pressed the button that only takes away: then the words come from `gone` of the model in `card.json`, because a filler has to hear what lies behind a thing and not its name. A model without `gone` is not asked to; one that has it takes its place. `ways` is what `ways_to_change` answers. `model` and `denoise` are null while the person leaves them alone, so that an AI that writes the words may still choose them. `slip/try.html?sheet=<id>` shows it alone.

## What bites

- ComfyUI's own `SaveImage` cuts to 8 bits, and its loader is off by a little for JPEG and 16-bit pictures. `Save, the rest untouched` therefore reads the file again and writes only the changed pixels. It finds the file only when the picture comes straight from a loader.
- The model draws a scene of its own when the mark fills the whole view. `around` 2 leaves it something to continue, and up to 3 where that costs no sharpness.
- Colours that leave the model differ a little from those that went in. `meeting.settled` measures that outside the mark and leaves out places that really changed. In the dark a small difference is already a real one: nearly black hair on a dark coat was once taken for a shade, and left the coat brown where the hair had been. It also measures the rim just inside, where a model likes to begin a shade of its own; without that a removed thing leaves a faint box on a plain wall.
- `Redraw the place` turns the denoise and, with it, how closely the filler looks at the old picture inside the mark. A lower denoise alone gives double lines and another person. A new thing comes only at 1, where the place is hidden from the filler. Even 0.65 does not promise the same person; a small mark does.
- At 1 the filler sees the outer four pixels of the mark. With none it draws past the mark and a ball is cut off flat; with eight or twelve red hair stays red when it should turn black.
- A mark in the exact shape of the thing does not help the filler: a sweater cut out to the pixel still came back in two colours. So there is no model here that finds shapes.
- Colours alone do not tell whether a mark cuts through a thing. Of thirteen whole marks three were called cut, and of fifty-two cut ones a third were missed, so nothing warns by itself. The button that takes away says that all of it has to be circled.
- An edit model likes to change the neighbour too: the trousers with the jumper. `reach` tells them apart by what a colour was and what it became. It cannot tell apart two things of one colour that touch each other and both changed; the words have to say what stays.
- `Put back what changed` tells how far it went as `ui={"underlight_facts": [...]}`. The hub keeps such facts with the picture, and `look` says them.

This part alone changes one marked place in a picture and leaves the rest as it was.
Along come the page and the chat with Text to image, and what it leans on: `finish`, `keep`, `poster`.
`python cli.py take circle --into <ComfyUI>`
