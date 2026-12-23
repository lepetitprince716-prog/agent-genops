# keep: what must stay, stays

| Function | What it does |
|---|---|
| `keep_lines` | puts the lines of a drawing back over a picture a model painted on them |
| `align`, `settle`, `drift` | finds how far a model moved the picture, moves it back, and measures what is left |
| `moved` | compares two whole pictures: where the drawing is another one, where only light or colour is, and the largest places. A night scene that became morning keeps its lines and counts as the same drawing |
| `carry_light` | takes only the light from a changed picture and leaves lines and colours |
| `skin_back` | gives the skin of faces and hands its old colour back where a model shifted it: measured on both pictures inside each place, moved through a soft mask, by one shift for the whole face or hand. A shift of more than 16 in lightness is no mistake and stays, and so does the shadow of a new hat on a face that is otherwise as it was |
| `smooth`, `without_strokes` | an edge-aware blur, and a picture without its thin strokes |

Pictures are float RGB from 0 to 1, all of one size. Everything runs on the processor.

`drift` needs the lines of a drawing and asks whether they are all still there. Give it real line art: lines that `trace` leaves out of a finished picture count as new ones. For two finished pictures take `moved`.

A model lightens a face evenly, a shadow less than the light, in proportion to how light the spot is. What changes from cheek to chin is the new expression: a shift that follows it leaves dirty patches, on dark skin first, where a few steps of lightness are half of all there is.

Models shift a picture by a few pixels, and not everywhere alike. Compare or blend only after `align`, or lines come out double.

`python underlight/check.py keep`

This part alone keeps what was not to change in a picture, as a library for Python.
Nothing else comes along, and there is no page.
`python cli.py take keep --into <ComfyUI>`
