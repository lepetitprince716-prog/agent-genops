# fonts

Every typeface, size, line height and space of the desk, and nothing of them anywhere else. The page, ComfyUI's editor and whoever lays a page of their own take the same two files:

```html
<html lang="ja" data-letters>
<link rel="stylesheet" href="/underlight/fonts/faces.css">
<link rel="stylesheet" href="/underlight/fonts/roles.css">
```

One hears who speaks: the desk letters with a round pen, the person writes by hand on yellow, the English for the model is a page of a book, a value is a figure. So a rule names a role, `font: var(--type-word)`, and never a size.

| Role `--type-…` | For | Voice, size/line |
|---|---|---|
| `hint` | the empty slip | hand 40/60; low page 32/48; up to 560 wide 26/40 |
| `sentence` | the slip once something is written | hand 22/32; 20/28; 18/26 |
| `line` | captions, steps, small slips, notes on the wall | hand 16/22 |
| `title` | head of a sheet, a drawer, a step of the training | pen, heavy 24/32 |
| `name` | envelopes, cards, the main button | pen, heavy 20/28 |
| `ruler` | LoRA, CFG, steps | pen, heavy 17/28 |
| `word` | what one presses or reads | pen 16/24 |
| `small` | names in an envelope, notes under something | pen 14/20 |
| `value` | the number of a ruler | figures 28/40 |
| `number` | size, seed, the values of five at once | figures 16/24 |
| `scale` | under a ruler, words with a number in them | figures and pen 14/20 |
| `book`, `page` | the English for the model, on the page and in the editor | book 16/24, 16/26 |

- Another voice in the same size: `font: var(--type-word); font-family: var(--file)`. The voices are `--pen`, `--hand`, `--book`, `--figures`, `--values` (words with digits) and `--file` (names of files and styles). A height in lines is `3lh`.
- Spaces: `--space-step` 4, `--space-beside` 8 between a number and a word, `--space-apart` 12 between two things one can press, `--space-sheet` 20 inside a sheet and `--space-table` 36 where it is the whole table, `--space-reach` 12 for paint that goes past the edge of the words, `--space-press` 44, `--space-ruler` 40 and `--space-scale` 20 for the rows of a ruler, `--space-rule` 1.5 for the line under a number.
- A script takes `fontOf('small')` for a canvas and `sizeOf('sentence')` as numbers from `type.js`.
- `name.svg` is the name of the desk: three i, in pencil, in line and in full.

## Languages

The face follows `:lang`. What a person wrote carries the language of its words: `put()` in `speaks.js` sees to it for every text the page lays, breaks Chinese between words, and `reading(field)` does the same over a field. Give the role to the element that carries the `lang`; a `font: inherit` below it keeps the face of the page.

The hand holds what people write with, GB 2312, Big5 level 1, JIS 1 and 2, KS X 1001 and Latin, in pieces of about 400 letters; a browser loads the piece in which a letter lies when somebody writes it. A letter outside comes from the school hand of the system. The pen holds the letters of our own texts. In names of files Han comes from the system.

## A new letter

A text with a letter no text had before turns `test_every_letter_of_a_title_is_in_the_typeface` red. `python underlight/fonts/cut.py <folder with the whole faces> pen heavy` cuts again and writes `files/`, `letters.json` and `faces.css`. It needs `fonttools` and `brotli`, and names each source with its address. The faces are under the SIL Open Font License 1.1, their texts lie in `licences/`; a cut one carries a name of its own inside.

## What bites

- `still.txt` names the files that write sizes of their own today. `python underlight/fonts/elsewhere.py <file>` shows where. When a file is clean, take its line out. The names `--body` and `--ul-letters` lead to the pen until the list is empty.
- A tool with a shadow root links `roles.css` in it too, for words of another language; `look` of `desk/page/tool/` does it.
- `data-letters` in ComfyUI's editor belongs on what is ours, never on the whole page.
- `tools/privacy_scan.py` reads the packed bytes and can find a word in them by chance. Look at the name table, then `python underlight/fonts/cut.py again <file> 1`, `2`, … packs the same font another way until it finds none.
- Weights are 500 and 600. The digits of the pen are not for values: its 0 is as round as its O.

This part alone sets a page or a node in the desk's typefaces, in five languages.
Nothing else comes along, and there is no page.
`python cli.py take fonts --into <ComfyUI>`
