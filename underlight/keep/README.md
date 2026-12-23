# keep: what must stay, stays

| Function | What it does |
|---|---|
| `keep_lines` | puts the lines of a drawing back over a picture a model painted on them |
| `align`, `settle`, `drift` | finds how far a model moved the picture, moves it back, and measures what is left |
| `carry_light` | takes only the light from a changed picture and leaves lines and colours |
| `smooth`, `without_strokes` | an edge-aware blur, and a picture without its thin strokes |

Pictures are float RGB from 0 to 1, all of one size. Everything runs on the processor.

Models shift a picture by a few pixels, and not everywhere alike. Compare or blend only after `align`, or lines come out double.

`python underlight/check.py keep`
