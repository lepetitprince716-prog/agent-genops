# apart: a picture taken apart into layers

Every thing comes off on a sheet of its own, and what was hidden behind it is painted in. Laid on each other again, the sheets are the same picture, byte for byte.

| File | What it does |
|---|---|
| `things.py` | which things there are, how far each reaches, what stands before what, and the place to paint anew behind each |
| `edges.py`, `matting.py` | the outline: a drawn line goes with its thing, a hair is as see-through as it was |
| `parting.py` | one thing and its shadow lifted off, and the ground that stays |
| `stack.py` | the last step: layers of 8 bits that give the picture back exactly |
| `pile.py` | the pile as it lies in the PSD: colour and lines apart for a coloured drawing, and a lamp's shade and light above all |
| `store.py` | what was found, kept by the file and what was asked |
| `nodes.py` | the three nodes: find, lay apart, save |
| `desk.py` | `find_layers` for the page and the chat, `take_layers` for the page, the kinds `things` and `before_light` for the card |

## How a thing is taken off

1. BiRefNet looks at the whole picture, or at the piece around a box or a drawn mark. Depth tells the order; a thing that lies inside another's outline is in front.
2. Behind the thing, and behind all that stood before it and touched it, Anima paints the ground. The hole is larger than the thing, so that no edge and no shadow is left to continue.
3. With the ground known, the cover of every pixel along the outline is solved again, and the thing gets its own colour back where the ground shone through.
4. What differs a little there is a detail of the ground and stays in it. What differs much is a trace of the thing and goes with it.
5. Colours are rounded last, from the back to the front, and the top layer at each place makes up for the rounding of those below.

## What bites

- The place painted behind a thing holds what stood in front of it too. Only `hole` of its own cover is looked at for its edge and shadow.
- A see-through pixel of the picture lies on one layer alone. A lamp's two layers would make it solid, so there the lit picture itself is taken apart.
- The network does not see shadows. They are measured: where the painted ground is lighter than the picture, the thing gets that much black.
- `depth` grows with the distance.
- A PSD holds 8 bits for each colour. The PNG beside it keeps all the bits of the original.

This part alone takes a picture apart into sheets and saves them as they lie on each other.
Along come the page and the chat with New picture, and what it leans on: `change`, `circle`, `drawings`, `finish`, `flats`, `keep`, `layers`, `light`, `moving`, `poster`, `trace`.
`python cli.py take apart --into <ComfyUI>`
