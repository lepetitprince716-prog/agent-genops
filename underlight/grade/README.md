# grade: other colours for a picture or a clip

Five rulers and a pull for the shadows, the midtones and the highlights. No model and no graphics card. Nothing that stands at rest is touched: a picture whose numbers are all at rest is given back as the very same file.

| File | Holds |
|---|---|
| `numbers.py` | what can be turned, how far, and where it rests |
| `rule.py` | the rule: light in, light out, worked out in OKLab |
| `cube.py` | a `.cube` read, written, and laid over colours |
| `work.py` | rule and table together, over a whole picture in strips |
| `match.py` | the numbers that tidy a picture, or bring it close to another one |
| `place.py` | a circled place as a share for every pixel, with its edge laid along what is drawn |
| `clip.py` | a clip, every frame at its moment, through the rule worked out as a table; its sound is copied as it is |
| `nodes.py`, `desk.py` | the nodes; what the page asks |
| `../cards/grade/`, `../desk/page/grade/` | the card; the rulers, looks and discs on the page |

## The rule is written twice

`rule.py` and `desk/page/grade/rule.js` say the same, one for the finished file and one for the graphics card while a hand turns a ruler. Change both. `test_grade.py` puts the same pictures through both and compares them; it needs Edge or Chrome and is skipped without.

## Looks are numbers

A look is an entry in `cards/grade/card.json` under `options`, nothing else. It is named by what one sees in it. Whatever a look or a borrowed picture gives can be turned further by hand.

What an AI turns opens the colours on the page and stands there with its reason. The page sends only what is different from what lies there, so a person holds what they turned and nothing else.

## What it cannot do

It changes colours, not light: a noon picture graded to evening keeps its noon shadows. A borrowed picture lends its warmth, its contrast and the colour of its dark and bright parts, not which thing has which colour.

A `.cube` holds what the whole picture does. What was circled does not go into it.

## What bites

- A colour that leaves what a screen can show goes back along its own hue, with its brightness kept. Clipping each of red, green and blue turns a strong blue violet.
- Taking saturation away in linear light does the same to blue. It is done in OKLab.
- `match.py` turns the rule itself until it fits, so whatever changes in `rule.py` changes what is found.
- A graded version starts from the picture before it, never from a graded one. Turning a ruler back and forth costs nothing.
- `UnderlightKeepGrade` writes its own file with 16 bits when the first one had them, and the first one's bytes when nothing was turned.
- No `@` in `rule.py`: several threads work on one picture, and numpy's matrix library made them wait for each other, on one computer for good.
- In a file with sound, nothing may be written before the picture stream is made. `clip.py` holds early sound back until then.
- A table of 65 steps differs from the rule by less than one step of 255 for 999 of 1000 colours, and by up to nine for the strongest ones.
- A browser keeps few WebGL drawings at a time. `Graded.close()` gives one back.

This part alone grades pictures and clips, and wears a look from a cube file.
Along come the page and the chat with Text to image, and what it leans on: `change`, `circle`, `drawings`, `export`, `finish`, `flats`, `keep`, `layers`, `moving`, `poster`, `trace`.
`python cli.py take grade --into <ComfyUI>`
