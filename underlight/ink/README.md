# ink: a line drawing from words

The card `words_to_lines` lets a model draw a line drawing and leaves only its ink. What comes out is a drawing like one brought from paper, so `flat_colours` and `colour_areas` take it as it is.

| File | What it does |
|---|---|
| `hands.py` | the five hands, pencil, pen, brush, even, one, and the words each puts in front of the person's |
| `lines.py` | takes paper, wash and specks away, and draws the lines twice as large. `even` and `one` open large black shapes into outlines |
| `node.py` | both as nodes: `UnderlightHand` before the words are read, `UnderlightInk` after the picture is developed |
| `weighing.py` | `open_strokes`, what the page needs to turn the weight under the hand |

The rule for the weight is `trace/weigh.py`, used by `picture_to_lines` too. `desk/page/strokes/weigh.js` is the same rule for the browser, and a test holds the two together.

## What bites

- The prompt on the page holds only what is to be seen. The hand is put in front inside the graph, so changing it asks nobody to write again.
- `x.own.png` lies beside a drawing whose weight was changed: the lines as wide as they were drawn first. Without it every turn would start from the last one.
- Pencil keeps soft edges. Its hatching is lines, a rubbed shade is not, and goes with the paper.
- An eye or a button stays black in every hand. Only shapes above `SMALLEST_OPENED` are opened.
- The same words, hand and seed with another weight run only the ink: the model does not draw again.

`python underlight/check.py ink`
