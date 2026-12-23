# drawings: a drawing on the desk

A drawing comes from paper, gets lines or colours, and stays the person's own: its marks are never drawn anew.

| Call | Who | What it does |
|---|---|---|
| `bring_drawing(file)` | chat, page | a scan, photo or PSD on a new sheet. A drawing leaves its paper as version 2; anything else stays as it is |
| `colour_areas(colours)` | chat, page | colours areas at once, without a model. Without `colours` it gives a map with numbers. `close` draws a line across an open outline |
| `open_colours` | page | what the page needs to change colours under the hand |
| card `picture_to_lines` | all | clean ink after a picture, see-through and as SVG strokes |
| card `flat_colours` | all | a model colours the drawing from words, and `flats` makes exact areas of it |

| File | What it does |
|---|---|
| `files.py` | reads and writes drawings with 8 or 16 bits. `x.clear.png` beside `x.png` holds the marks with nothing behind them; a picture that has one is a drawing. `x.own.png` holds its lines as wide as they were before the weight was changed |
| `kept.py` | `x.areas.png`, `x.lines.png`, `x.shade.png`: what a change of colour needs later |
| `laid.py` | flats under lines as a picture and as a PSD: Lines, Light, Shadow, Flats |
| `chart.py`, `numbered.py`, `palette.py` | colours as they are given, the map with numbers, the colours of another picture |
| `strokes_svg.py` | lines as strokes, one path along the middle of each |

The page part is `desk/page/colours/`.

## What bites

- The PSD holds 8 bits per colour. The PNGs keep the 16 of a scan.
- The PSD of a large scan takes seconds, so it is written after the picture is there and joins the version a moment later.
- Anima reads only English. The line patch wants dark lines on white; the other way round it paints a night.
- Lines that close an outline are kept in the file of the areas. They all count together, since a figure may be open in two places.
- `layers_file` writes the PSD when somebody saves before it is there.
- Areas are found once per version. When `find_areas` changes, old versions keep their old areas.

`python underlight/check.py drawings`
