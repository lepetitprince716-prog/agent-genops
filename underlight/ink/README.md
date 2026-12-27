# ink: a line drawing from words

The card `words_to_lines` lets a model draw a line drawing and leaves only its ink. What comes out is a drawing like one brought from paper, so `flat_colours` and `colour_areas` take it as it is.

| File | What it does |
|---|---|
| `hands.py` | the five hands, pencil, pen, brush, even, one, and the words each puts in front of the person's: tags for Anima, sentences for MOSS-Image and Krea 2 |
| `trace/drawn_by_model.py` | takes paper, wash and specks away, and draws the lines twice as large. `even` and `one` open large black shapes into outlines |
| `node.py` | both as nodes: `UnderlightHand` before the words are read, `UnderlightInk` after the picture is developed |
| `weighing.py` | `open_strokes`, what the page needs to turn the weight under the hand |

The rule for the weight is `trace/weigh.py`, used by `picture_to_lines` too. `desk/page/strokes/weigh.js` is the same rule for the browser, and a test holds the two together.

## Which model

The same fifteen sentences were drawn four ways: by Anima, MOSS-Image and Krea 2 as line drawings, and by MOSS-Image in flat colours to be traced afterwards. Tracing lost: every drawing comes out in the same thin hand, whichever was asked for, and what is dark before something dark is missing, such as the head of a heron or a child's hair. Of the three that draw lines, MOSS-Image follows the view and the empty places best and left the ground clean fifteen times out of fifteen, so it comes first; Krea 2 has the livelier hand but at times shows a sheet lying on a table; Anima draws rich figures and forgets half of what stands around them.

## What bites

- The words for a hand say `ground`, never `paper`: Krea 2 photographs a sheet with the table around it.
- A line counts by its own darkness, not by a fixed one: MOSS-Image draws pencil so faint that a fixed one loses half of it. `NOISE` and the grain of the picture say what is paper.
- The prompt on the page holds only what is to be seen. The hand is put in front inside the graph, so changing it asks nobody to write again.
- `x.own.png` lies beside a drawing whose weight was changed: the lines as wide as they were drawn first. Without it every turn would start from the last one.
- Faint pencil stays faint. Its hatching is lines, a rubbed shade is not, and goes with the paper.
- An eye or a button stays black in every hand. Only shapes above `SMALLEST_OPENED` are opened.
- The same words, hand and seed with another weight run only the ink: the model does not draw again.

`python underlight/check.py ink`

This part alone draws a line drawing from words, with only the ink left.
Along come the page and the chat with Text to image, and what it leans on: `change`, `circle`, `drawings`, `finish`, `flats`, `keep`, `layers`, `moving`, `poster`, `trace`.
`python cli.py take ink --into <ComfyUI>`
