# drawings: a drawing on the desk

A drawing comes from paper, gets lines or colours, and stays the person's own: its marks are never drawn anew.

| Call | Who | What it does |
|---|---|---|
| `bring_drawing(file)` | chat, page | a scan, photo or PSD on a new sheet. A drawing leaves its paper as version 2; anything else stays as it is |
| `colour_areas(colours)` | chat, page | colours areas at once, without a model. Without `colours` it gives a map with numbers. `close` draws a line across an open outline |
| `way_to_lines` | page | which way to lines suits a picture when nobody says so; `make` finds it out the same way. Only a drawing in lines has its own (`trace.are_lines`). A photo, a painting or a coloured drawing is drawn anew by FLUX.2 klein where it lies, and traced where it does not. Over its own lines the card goes back to the picture under them |
| `open_colours` | page | what the page needs to change colours under the hand |
| card `picture_to_lines` | all | clean ink after a picture, see-through and as SVG strokes |
| card `flat_colours` | all | a model colours the drawing from words or after another picture (`like`), and `flats` makes exact areas of it |

| File | What it does |
|---|---|
| `files.py` | reads and writes drawings with 8 or 16 bits. `x.clear.png` beside `x.png` holds the marks with nothing behind them; a picture that has one is a drawing. `x.own.png` holds its lines as wide as they were before the weight was changed |
| `kept.py` | `x.areas.png`, `x.lines.png`, `x.shade.png`: what a change of colour needs later |
| `laid.py` | flats under lines as a picture and as a PSD: Lines, Light, Shadow, Flats |
| `chart.py`, `numbered.py`, `palette.py` | colours as they are given, the map with numbers, the colours of another picture |
| `redrawn.py` | what FLUX.2 klein is told for a line drawing, and its lines laid over the picture in its size |
| `strokes_svg.py` | lines as strokes, one path along the middle of each |

The page part is `desk/page/colours/`; `beside.js` is the second picture whose colours a drawing gets (`cards/colours_from`). Any colour of the chart can be dragged onto another, and the two change places.

## What bites

- The PSD holds 8 bits per colour. The PNGs keep the 16 of a scan.
- The PSD of a large scan takes seconds, so it is written after the picture is there and joins the version a moment later.
- Anima reads only English. The line patch wants dark lines on white; the other way round it paints a night.
- Lines that close an outline are kept in the file of the areas. They all count together, since a figure may be open in two places.
- `layers_file` writes the PSD when somebody saves before it is there.
- The other picture goes in at 0.09 megapixels. At 1 its people and flowers came into the figures, at 0.09 only onto empty paper, which `flats/paper.py` gives one colour unless `ground` is on. The model still paints things in the colours it knows them in, a dragon red after a blue evening, so `flats/matching.py` takes colours the other picture does not have back to its own. Cut into tiles it left patches.
- After another picture the colours stay as the model chose them. Moving each area to the nearest main colour of that picture was tried: from 0.05 in OKLab on faces turned grey and pale stone turned pink, below that it changed nothing worth seeing.
- FLUX.2 klein draws photos anew, not MOSS: MOSS often leaves out what stands behind, a garden, house fronts, a brick wall.
- Areas are found once per version. When `find_areas` changes, old versions keep their old areas.

`python underlight/check.py drawings`

This part alone brings a drawing from paper, gives it colours, and makes lines of a picture.
Along come the page and the chat with New picture, and what it leans on: `change`, `circle`, `finish`, `flats`, `keep`, `layers`, `moving`, `poster`, `trace`.
`python cli.py take drawings --into <ComfyUI>`
