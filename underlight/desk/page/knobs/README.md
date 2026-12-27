# knobs

What one turns, once for all doors: the page imports it, and ComfyUI's editor takes it from `/underlight/page/knobs/`. It knows no server and no ComfyUI. All it has comes from a `door`.

| File | Does |
|---|---|
| `ruler.js` | one value: the scale, the number to write over, the words at their numbers |
| `slim.js` | the same ruler in one low row, for the lamp, the letters, the colours and the stage |
| `several.js` | what a card has one or more of, such as its lamps: which one is in the hand, one more, one less, and its rulers in low rows |
| `panel.js`, `list.js` | all rows of a sheet, the other parameters, giving back, when to draw; a list that opens at what was touched |
| `hang.js` | five values as one strip under the ruler |
| `pair.js` | the picture before, to compare with |
| `brought.js` | the value that is drawn with where the sheet holds one that cannot be, and the line that says so (`knob.brought`) |
| `places.js` | where marks, words and bands lie; only numbers, tested with Node |
| `pencil.js` | lines drawn by hand, their roughness in the points |
| `knobs.css`, `texts/` | the look, and its words in five languages |

## The door

| | |
|---|---|
| `say(key, facts)` | a text |
| `knobs()` | the last answer of `knobs_of`, or `null` |
| `values()`, `turn(values, { still })`, `heed(act)`, `layOut(names)` | as in `ARCHITECTURE.md`. `values().styles` holds the worn styles with their strengths, `values().lamps` the lamps. A door that leaves such a list out shows no rulers for it. `heed` also calls when `knobs()`, `before()`, `five()` or `isDrawing()` has changed |
| `letGo()` | a turn has ended: one step back, and asking `knobs_of` again |
| `giveBack(names)` | the AI may turn these again |
| `before()` | the picture under the one on top: `{ picture, was: { cfg: 3, seed: 4107, styles: [...] } }`, `was` with only what is different, or `null`. `alone` when the one on top has no picture, because it failed or was stopped: the earlier one lies there itself then, and nothing is compared |
| `putBefore()` | that picture comes on top, nothing is drawn |
| `holdBefore(on)` | it lies over the present one while `on` |
| `tryFive(id, style, values)` | without `values` the server chooses |
| `five(version)` | the strip as it is now, see below |
| `pickOne(number, version)` | goes on with one of the five; the person holds its value |
| `drawWith(version, knob, value)` | the strip goes, the value is turned and drawn: for one that lies between two of the five |
| `closeFive(version)`, `stop()` | the picture from before is on top again; the drawing ends and what is there stays |
| `outside()` | `Sheet.outside`: the names somebody laid out, or `null` for the usual ones |
| `canTryFive(knob)` | whether the picture on top can be drawn five times now |
| `drawAtOnce(on)` | the person chooses when to draw |

Not every door has these: `key()` gives the one button that draws, and the panel puts it at its foot; `openStyles()` opens the place where styles are chosen, unless `wearsStyles()` says that this card has none; `undo()` gives what takes the last giving back back, or nothing; `others()` more rows for the list of other parameters, `[{ name, act }]`; `face(knob, value)` a small picture for a row of a list, no higher than the row, or nothing; `first()` elements of the door that belong above the rulers, such as the model that draws; `extra()` those that belong under them, such as what should not be in the picture.

`five(version)`: `{ knob, ratio, look: { x, y }, value, drawing, pictures: [{ number, value, src, drawing, share, preview }] }`, in the order they hang. `value` is that of the picture before. `look` is the place to begin with, 0 to 1, or nothing for the middle. `number` counts as the server does. `src` is there when a picture is finished; `drawing`, `share` and `preview` belong to the one that is being drawn. `hang(door, version)` asks for it at every `heed`.

`ruler({ knob, say, turned, letGo, five, back, choose })` gives `{ element, set({ value, drawn, before, held, by, why, five }), busy() }`. Whoever needs only one ruler takes only that. A `knob` with `grows` gives every factor the same room: for 1 to 200, or 1e-6 to 1e-3.

Colours: `--knob-paper`, `-text`, `-quiet`, `-mark`, `-tick`, `-yellow`, `-youink`, `-key`, set by the door on anything around it. `-key` is the colour of the button, its letters are `-paper`. `-run` is the wax line of what is being drawn.

## What bites

- A turn is many `turned(value, { still: true })`, one with `still: false`, then `letGo()`. A step back belongs into `letGo`.
- `set()` while a hand is on the ruler is kept back. The next `set()` after letting go brings it.
- The wheel turns a ruler only when it has the focus: over ComfyUI's table it would turn values by accident.
- A typed number stays as it was typed, and its place grows with it. Only the ruler goes by steps. One beyond the range becomes the end, and the word at that end says so.
- A mark without its word means nothing: where 推荐 finds no room on the strip, its dot goes too.
- The strip stretches its ruler where values lie close together, so that no band gets too narrow: `strip()` in `places.js`.
- Under `pointerdown` the event does not go on, or ComfyUI drags the sheet. The page's own `pointerdown` in `live.js` listens on the way down.
- A list opens in the browser's top layer, but stays where it was opened in the document: so it has the colours of its sheet, and no scaled table bends it.
- A row is laid anew only when what it shows has changed. The panel itself is one element for the whole life of the page; hang it back wherever the sheet is laid again.
- Marks and lines have no `filter`: ComfyUI's table is scaled, and a filter is worked out anew at every zoom.
