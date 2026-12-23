# desk

The page at `/underlight/`: a light table with one sheet on it, the person's yellow slip beside it, and everything else at rest. Plain modules, no build step, nothing from the internet.

| File | Does |
|---|---|
| `opening.py` | one answer with everything the page needs, and what the person chose for it |
| `drawing.py` | draws what the page shows; an AI's words stay until the person changes the idea |
| `waiting.py` | keeps an idea until its model has arrived, also across a restart |
| `letter.py`, `letter.md` | what is copied for an AI that cannot reach the desk, and how its answer is read |
| `page/state.js` | what the server last said, and what the person has not sent yet |
| `page/actions.js` | everything a click does |
| `page/table.js`, `work.js`, `others.js`, `sheets.js` | the lit sheet; the slip and its settings; earlier words; the other sheets |
| `page/dials.js`, `controls.js` | which value counts for a setting, turning it and giving it back; the rows that show it |
| `page/wearing.js` | opens the drawers with what is in hand, and shows the styles and the base model a picture wears |
| `page/first.js`, `drawer.js`, `tasks.js` | first start; models, computer and AI programs; downloads |

## Adding something

- `open_page` gives every card with its envelope, words, pictures and what is still to download (`lacks`, in bytes, for each model). A picture of one's own is the last card in the first envelope: `own/`. Its photo shows a drawing by Gustave Caillebotte, CC0, Cleveland Museum of Art.
- A card's controls are drawn from `card.json`. A card that takes a `mark` gets the slip of tracing paper in `page/slip/`.
- A button appears only while the server offers its operation (`desk.offers`).
- A new view calls `view(draw)` and fills its place with `fill(place, key, make)`. `key` holds everything the place shows; nothing is rebuilt while it stays the same, so focus and scrolling survive.
- Words go into `texts/`, never into the code. A title in the marker face (`desk.title.*`) needs `python fonts.py <LXGW Marker Gothic.ttf>` afterwards, which writes `page/fonts/marker.woff2` with just the letters in use. It needs `fonttools` and `brotli`. Without the file, titles use the system's face.

## What bites

- Troubles are stored in the language they happened in. `told()` in `server.js` words them again. A fact that is itself a text, such as the name of a style, has to travel as `{"text": key}`, or it stays behind in the old language.
- What is laid on a slip lives only in the page, so the slip keeps its language until it is taken off.
- `choose()` does not go through `act()`: a success there takes the trouble on the page away.
- A version that is drawn again keeps its name, so its file is part of the picture's address. Use `pictureAt`.
- A changed place belongs to the words of the picture it was changed on: `drawnFromWords`.
- Questions and troubles lie in `#notes`, outside `#table`: the table is a layer of its own, and nothing inside it can cover the slip.
- Firefox has no `field-sizing`; `fit()` in `work.js` does it there.
