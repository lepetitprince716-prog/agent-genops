# flats: clean areas of colour under lines

| Function | What it does |
|---|---|
| `areas.find_areas(marks, guide, palette)` | the areas between the lines, white, or coloured as a painted picture (`guide`) is. Returns `Areas`: a map of numbers and the colour of each |
| `Areas.changed({"3": "#c23a2e", "#ffffff": "#f4e9d8"})` | new colours by number, or for everything that has a colour now |
| `Areas.divided(cover, lines)` | divided along lines somebody drew across an opening. New areas are numbered on, so earlier colours stay where they are |
| `areas.enlarged(labels, shape)` | the map in the size of the drawing, with smooth edges |
| `areas_redrawn(marks, guide, palette, ground, like)` | the same, and the guide for `shade`, for a picture that a model drew anew, as models that edit pictures do. It closes the lines that the drawing leaves open, so its own areas say what belongs together and the drawn lines say where a colour ends. Without `ground` the empty paper around what is drawn gets one colour. With `like`, colours that this other picture does not have change to its own (`matching.py`); skin and the white of eyes stay, without `ground` the paper too |
| `regions`, `split`, `paint` | the three steps inside: areas from lines, divided where the guide shows two materials, one colour each |
| `shade`, `stack` | what is left of the guide as a shadow and a light layer |

The areas meet in the middle of a line, so no white shows beside it. Gaps are closed, specks join the neighbour they share most with; a small spot of a colour of its own, such as an eye, stays.

## What bites

- The map is made at 1600 pixels on the longer side at most and then enlarged. The lines are never reduced. A sheet of 8,000 pixels takes seconds this way, and details of a flat smaller than 5 of its pixels are lost.
- An area that takes in the paper and nearly half the sheet is looked at again with wider gaps closed (`opening.py`). This may also cut a large background in two. What is open wider still needs a line or a guide.
- `find_areas` takes a darker area beside a lighter one of the same material for its shadow and gives it the lit colour. In a picture drawn anew each area has its colour already, so `areas_redrawn` turns that off (`shaded=False`): it made a grey-green head white beside white teeth.
- Empty paper is what the large areas at the edge are when they go at least seven tenths of the way around. When the guide changes its colour at a line between two of them, they are wall and floor, and a drawn room or street stays as it was painted. What lies on empty paper goes when less than half of its border is drawn, when it covers more than 3% of the sheet, touches no figure, or has the colour of something that went. So a large limb with an open outline takes the colour of the paper; turn `ground` on for such a drawing.
- A guide divides an area where two materials meet at a crisp edge. Shadows and soft gradients do not.

`python underlight/check.py flats`

This part alone finds the areas in a line drawing, as a library for Python.
Nothing else comes along, and there is no page.
`python cli.py take flats --into <ComfyUI>`
