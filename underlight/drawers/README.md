# drawers: base models, styles, pictures and node packs

One panel with four drawers and one search box. It lists what is in ComfyUI's own folders, says whether a style fits, and knows how every picture was made.

| File | What it does |
|---|---|
| `files.py`, `header.py`, `facts.py` | which files there are, their first bytes, and the notes beside them |
| `blocks.py`, `families.py`, `fit.py` | whether a style fits a base model, measured from the sizes in both files |
| `library.py`, `store.py`, `search.py` | what was read once is kept in `user/underlight/drawers/seen.db` |
| `picture_file.py`, `memory.py`, `gallery.py`, `on_sheets.py` | what pictures remember: ours, ComfyUI's, A1111's and NovelAI's |
| `sharing.py` | a copy with nothing private in it |
| `away.py` | putting away and bringing back. Nothing is deleted |
| `hand.py`, `order.py`, `worn.py` | what belongs to the sheet in hand, and how a picture wears styles |
| `ours.py` | a file of our list, known by name and size, has the name, the words and the strength of `models.json`, and `models.for.<id>` as the line below its name; a note beside the file goes before them. What the person calls it (`own.py`) goes before all of this, then the name of the list, then what the file says, then the file: `Thing.title` decides. It is found by all of these, by its id and by that line in any language. A file that only helps a model, such as a ControlNet, is told apart from the styles here and lies last |
| `word_styles.py` | styles of `models.json` that are only words. They are worn like the others, without a strength and without a loader |
| `finding.py`, `acting.py` | `find_things` and `use_thing`, the two operations an AI has |
| `drawer.py`, `door.py`, `faces.py` | what the page asks for, and the reduced pictures |
| `three_nodes.py`, `partners.py`, `for_anyone.py` | the nodes, and the exchange for ComfyUI's own |

## Open the drawers from a page

```js
import { openDrawers } from './drawers/drawers.js'

openDrawers({
  on: 'style', sheet: desk.sheet?.id, model: desk.model, styles: desk.touched.styles ?? top()?.settings.styles ?? [],
  wear: styles => change({ styles }),
  drawWith: ({ model, base, styles = [] }) => change({ base, styles }, model),
  lay: ({ sheet }) => lift(sheet)
})
```

`styles` and `base` are settings of `make` and `draw`, though no card lists them as controls. An empty list takes all styles off, and the words they waited for go with them.

## Add a kind of base model

In the pack's folder, `python drawers learn <id> <name> <model file>` reads the sizes from one of its files into `families.json`. List there, under `files`, the ids its files have in `models/models.json`, to judge a style before the model is downloaded.

## What bites

- A style that fits loads. It does not say that the result looks right.
- Kinds that differ only in depth (28, 40 and 52 layers) load each other's styles and change only some layers. These say "hard to say".
- `.ckpt`, `.pt`, `.pth` and `.bin` can run code. They are listed by name and never opened.
- Folders may overlap or be reached twice. Files are joined by their real path.
- `_put_away` lies beside the model folder, on the same drive. A move is written down before it begins, so one that was cut short can still be brought back.
- The words of a picture made elsewhere are not told to an AI until the person allows it.
- `sharing.py` writes the pixels anew. When you add something to the lines in `told`, add it to the test that looks at the bytes.
- Windows checks a file at its first opening: about 7 ms, later under 1 ms. So files are read several at once, and a second run says nothing about the first.
- Editing `texts` needs a restart of ComfyUI.

This part alone looks through styles, models and pictures, and draws Text to image with them.
Along come the page and the chat with Text to image.
`python cli.py take drawers --into <ComfyUI>`
