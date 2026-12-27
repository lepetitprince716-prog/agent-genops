# cast: the same person again

Somebody from a picture is drawn in another place, doing something else. Whoever comes back often gets a name and stays on the desk; from then on a sentence with that name is enough, on the page and in a chat. An animal or a lantern with legs is a person too.

| File | Holds |
|---|---|
| `people.py` | who is known: `user/underlight/cast.json`, their pictures in `input/underlight/cast/`, and how a name is found in a sentence |
| `casting.py` | who is in this picture, and what the model is told about them; the class of the card |
| `colours.py` | which strong colours of a figure cannot be found again in the new picture |
| `figure.py`, `door.py` | the small cut-out, kept once per picture and read by the page |
| `nodes.py`, `desk.py` | the nodes; what the chat and the page ask |
| `../cards/same_person/`, `../cards/writing/klein_again.md`, `../desk/page/cast/` | the card; how one writes for it; the row of figures on the page |

## Who is meant

1. Whoever is laid down: `settings.cast`, one to three names, versions (`abcd/v2`) or files.
2. Else whoever is named in the words.
3. Else whoever was in the version before, from their first picture and not from the last one: every new picture is a little off, and the figure would drift away.
4. Else the picture on the table.

A version keeps names and files, so an older sheet still draws after somebody was renamed or let go.

## What the model hears

The words say what happens now. `casting.told` adds a line for each picture: who is in it and what stays. A line somebody rewrote on the page is left as it is. Clothes that the sentence names itself win over those in the picture.

## What bites

- A name in Latin, Greek or Cyrillic letters is a word of its own, but a Korean or Japanese ending may follow it. The rule is written twice, in `people.py` and `desk/page/cast/spelled.js`.
- In a chat a name only calls this card with its large and small letters as they were given: Rose is somebody, a rose is a flower.
- The colours say something only about strong ones, and nothing where the whole picture lies in one light. They cannot tell a face.
- An outline is found by reckoning on an even ground. Elsewhere BiRefNet draws it when it lies here already; otherwise the figure stays a small print. Nobody downloads a model for that.

This part alone draws somebody from a picture again in another place, and keeps who comes back often.
Along come the page and the chat with Text to image, and what it leans on: `change`, `circle`, `finish`, `flats`, `keep`, `poster`.
`python cli.py take cast --into <ComfyUI>`
