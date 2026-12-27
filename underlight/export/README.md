# export

A finished picture leaves the desk: `save_as` writes one file for the place it goes to, and `show_save` shows the same thing on the page before it is written.

| File | What is in it |
|---|---|
| `desk.py` | the operations `save_as`, `show_save` and `show_saved` |
| `places.py` | the places a person can choose, taken from `sizes.json` |
| `cut.py` | which part of the picture goes out, and what happens to the words of a poster then |
| `press.py` | the PDF for a print shop: inks, bleed, cutting marks, letters as shapes |
| `crop.py`, `sheet.py`, `files.py`, `pdf.py`, `inks.py`, `marks.py` | the same steps for a program that calls them one by one |
| `../desk/page/saving/` | the slip on the page |

## A new size

Add it to `sizes.json` with the page where the size is written down. `save_as` takes its `id` at once. To put it on the page, name it in `SHOWN` in `places.py` and add `export.place.<id>` to the texts.

## A shape

`16:9`, `3:4` or any other up to 5 times as long as wide: cut like a place, in the picture's own pixels. While ComfyUI runs, a chat sees a cut before it is saved and answers with `cut_is_right`; a wrong try leaves nothing in the person's folder.

## Paper by its size

A place is also any size, 2 cm to 1.5 m, with who prints it behind: `30x40cm`, `4x6in photo`, `round 5cm`, `8.5x11in sheet`. `place_of` reads it.

| Behind the size | The file |
|---|---|
| nothing | a PDF for a press: its inks, bleed, cutting marks. A round sticker has its cut as a line in the spot colour `CutContour` |
| `photo` | a JPG of exactly that size, for a photo printer |
| `sheet` | a PDF with the whole picture inside the edge a copier leaves white, to be printed at 100 % |

`THINGS` holds what the page offers in the card `to_print`: a thing, who can print it, the sizes it comes in. `../desk/page/saving/paper.js` shows it at its true size beside a door or a pencil.

## What bites

- A copy for others is drawn anew and never copied. The file name counts too: it is made of the title on the poster and the place, not of the person's idea.
- A head counts more than all the rest of a picture, so no cut goes through one. The networks that find faces are those of `finish`; until somebody has fetched them, the cut goes by what stands out.
- Words are never cut. The frame is moved so that they stay inside. If that would lose what the picture is about, they are set again: on one of several parts that may go out, or on coloured paper below or beside the picture where it is too full for them. If they fit nowhere, the poster gets more paper.
- A poster that stands on coloured paper keeps that colour, the colours of its words and the whole picture. A picture framed by paper is never cut: the paper grows around it. A strip beside a picture stays a strip: on a sheet of another shape its words are set anew, and on one that stands the picture gives a little of its sides. A picture in the lower right corner of its paper stays there on a sheet that stands. Only where the words find no place on it do other parts and papers count. Whatever changed is told: the page says how much of the picture is left, a chat hears `paper` and `cut` and sees the picture that was saved.
- A print often has a bare edge. It stays on all four sides or goes from all four, because on two it looks like a mistake.
- On paper the picture keeps its pixels from 200 dots per inch upwards. Below that it is made finer softly, because a press shows single pixels as squares. This adds no detail: `soft` goes by the pixels it had. The page says from how far away it looks sharp.
- Letters go into the PDF as one-bit shapes at twice the resolution the browser drew them in. Small near-black type is printed with black ink alone and over the picture.
- The printing profile (8.7 MB) is fetched when somebody first prints. `profiles.json` says which others exist and what their owners allow.
- `mine` writes the bytes of a PNG as they are. Anything that changes them loses the workflow inside.

This part alone saves a picture for the place it goes to: a screen, a paper, a printer.
Along come the page and the chat with Text to image, and what it leans on: `change`, `circle`, `drawings`, `finish`, `flats`, `keep`, `layers`, `moving`, `poster`, `trace`.
`python cli.py take export --into <ComfyUI>`
