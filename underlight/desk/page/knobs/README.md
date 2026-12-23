# knobs

What one turns, once for all doors: the page imports it, and ComfyUI's editor takes it from `/underlight/page/knobs/`. It knows no server and no ComfyUI. All it has comes from a `door`.

| File | Does |
|---|---|
| `ruler.js` | one value: the scale, the number to write over, the words at their numbers |
| `panel.js` | all rows of a sheet, the other parameters, giving back, when to draw |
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
| `drawAtOnce(on)` | the person chooses when to draw |
| `key` | the one button that draws, an element of the door. Without it the panel ends above |
| `openStyles()` | optional: where another style is chosen |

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
- Marks and lines have no `filter`: ComfyUI's table is scaled, and a filter is worked out anew at every zoom.
