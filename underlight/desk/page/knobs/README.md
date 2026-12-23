# knobs

What one turns, once for all doors: the page imports it, and ComfyUI's editor takes it from `/underlight/page/knobs/`. It knows no server and no ComfyUI. All it has comes from a `door`.

| File | Does |
|---|---|
| `ruler.js` | one value: the scale, the number to write over, the words at their numbers |
| `panel.js`, `list.js` | all rows of a sheet, the other parameters, giving back, when to draw; a list that opens at what was touched |
| `hang.js` | five values as one strip under the ruler |
| `pair.js` | the picture before, to compare with |
| `places.js` | where marks, words and bands lie; only numbers, tested with Node |
| `pencil.js` | lines drawn by hand, their roughness in the points |
| `knobs.css`, `texts/` | the look, and its words in five languages |

## The door

| | |
|---|---|
| `say(key, facts)` | a text |
| `knobs()` | the last answer of `knobs_of`, or `null` |
| `values()`, `turn(values, { still })`, `heed(act)`, `layOut(names)` | as in `ARCHITECTURE.md`. `values().styles` holds the worn styles with their strengths. `heed` also calls when `knobs()`, `before()`, `five()` or `isDrawing()` has changed |
| `letGo()` | a turn has ended: one step back, and asking `knobs_of` again |
| `giveBack(names)` | the AI may turn these again |
| `before()` | the picture under the one on top: `{ picture, was: { cfg: 3, seed: 4107, styles: [...] } }`, `was` with only what is different, or `null` |
| `putBefore()` | that picture comes on top, nothing is drawn |
| `holdBefore(on)` | it lies over the present one while `on` |
| `tryFive(id, style, values)` | without `values` the server chooses |
| `five(version)` | the strip as it is now, see below |
| `pickOne(number)`, `closeFive()`, `stop()` | |
| `outside()` | `Sheet.outside`: the names somebody laid out, or `null` for the usual ones |
| `canTryFive(knob)` | whether the picture on top can be drawn five times now |
| `drawAtOnce(on)` | the person chooses when to draw |

Not every door has these: `key()` gives the one button that draws, and the panel puts it at its foot; `openStyles()` opens the place where styles are chosen; `undo()` gives what takes the last giving back back, or nothing; `others()` more rows for the list of other parameters, `[{ name, act }]`; `extra()` elements of the door that belong under the rulers, such as what should not be in the picture.

`five(version)`: `{ knob, style, ratio, look: { x, y }, value, pictures: [{ value, src, share, preview }] }`. `look` is the place of the picture to begin with, 0 to 1. `src` is there when a picture is finished; `share` and `preview` while it is drawn.

`ruler({ knob, say, turned, letGo, five, back, choose })` gives `{ element, set({ value, drawn, before, held, by, why, five }), busy() }`. Whoever needs only one ruler takes only that.

Colours: `--knob-paper`, `-text`, `-quiet`, `-mark`, `-tick`, `-yellow`, `-youink`, `-key`, set by the door on anything around it. `-key` is the colour of the button, its letters are `-paper`.

## What bites

- A turn is many `turned(value, { still: true })`, one with `still: false`, then `letGo()`. A step back belongs into `letGo`.
- `set()` while a hand is on the ruler is kept back. The next `set()` after letting go brings it.
- The wheel turns a ruler only when it has the focus: over ComfyUI's table it would turn values by accident.
- A typed number stays as it was typed. Only the ruler goes by steps.
- The strip stretches its ruler where values lie close together, so that no band gets too narrow: `strip()` in `places.js`.
- Under `pointerdown` the event does not go on, or ComfyUI drags the sheet. The page's own `pointerdown` in `live.js` listens on the way down.
- A list opens in the browser's top layer, but stays where it was opened in the document: so it has the colours of its sheet, and no scaled table bends it.
- A row is laid anew only when what it shows has changed. The panel itself is one element for the whole life of the page; hang it back wherever the sheet is laid again.
- Marks and lines have no `filter`: ComfyUI's table is scaled, and a filter is worked out anew at every zoom.
