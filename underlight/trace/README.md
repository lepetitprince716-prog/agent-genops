# trace: lines from pictures, and marks from paper

| Function | What it does |
|---|---|
| `from_paper(scan)` | a scan or a phone photo of a drawing: finds the sheet, lays it straight, crops it, evens the light and lifts the marks as they are. `None` when the picture is no drawing on paper |
| `trace(picture, kind, detail, weight)` | clean ink drawn after a picture: `drawn`, `photo` or `manga` |
| `are_lines(marks)` | whether marks on paper are a drawing in lines, and not a thing before a white wall or a sheet full of colour. Edges alone do not tell a coloured drawing from a photo |
| `lift(scan)` | only the last step of `from_paper`, for a sheet that lies straight already |
| `ink(cover)` | lines as black marks with nothing behind them |
| `line_drawing(picture, hand)` | the ink of a line drawing that a model made, twice as large, without paper, wash and specks |
| `weigh(cover, weight)` | the same lines thinner or thicker, from half to double; 0.5 leaves them as they are |

Pictures are float RGB from 0 to 1. Nothing here needs a model or a graphics card; `net.py` can add a line network when its weights are there.

## What bites

- A dark shape on a sheet looks like a sheet on a dark table. `sheet.py` therefore asks that the paper is not much darker than what lies around it.
- Lifting keeps pencil as pencil and blue as blue. Tracing draws new lines. A person's own drawing is lifted, never traced, unless they ask for ink.
- An old photo that has yellowed looks like brown paper with chalk on it, and a wall in it like a sheet. It has one brown all over and broad greys; no other among 139 drawings, paintings and photos had both. Five photos aged by a program were all cut up before this was asked, none since. A yellowed photo of only a few large plain shapes can still pass for a drawing; `bring_picture` with `whole` and the button on the page keep it whole.
- A photo gives outlines where the light or the colour changes, because an animal on a beach may be as light as the sea behind it. An outline that only the colour gives is left out within about 1% of the picture's width from one that the light gives, or every edge would be two lines. So the tail before a wave can be missing.
- Finding the sheet takes 1 to 3 s and lifting 1 to 4 s for 8 to 10 megapixels.

`python underlight/check.py trace`

This part alone finds the lines of a picture, as a library for Python.
`keep` comes along; there is no page.
`python cli.py take trace --into <ComfyUI>`
